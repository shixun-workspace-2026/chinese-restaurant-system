"""Check multi-turn DeepSeek compatibility against a loopback provider and demo DB."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from unittest.mock import patch
from uuid import uuid4

from app.core.security import verify_guest
from app.db import transaction
from app.schemas.contracts import Ask
from app.services.agent import history, respond


def verify(token, dishes):
    tea=dishes["DRINK-02"]["id"]
    fish=dishes["ZHE-01"]["id"]
    calls_seen=[]

    class Endpoint(BaseHTTPRequestHandler):
        def log_message(self,*_):
            pass

        def do_POST(self):
            data=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert data["tool_choice"]=="auto" and data["thinking"]=={"type":"disabled"}
            assert self.headers["Authorization"]=="Bearer test-only"
            messages=data["messages"]
            text=next(m["content"] for m in reversed(messages) if m["role"]=="user")
            if "断线" in text:
                self.send_error(503)
                return
            tools=[]
            answer=""
            if messages[-1]["role"]=="tool":
                outcomes=[json.loads(m["content"]) for m in messages if m["role"]=="tool"]
                if "汤底" in text:
                    assert any(r.get("result",{}).get("dish",{}).get("id")==fish for r in outcomes)
                    assert any(r.get("result",{}).get("evidence") for r in outcomes)
                if "两杯" in text:
                    assert outcomes[-1]["result"]["items"][0]["quantity"]==2
                answer="我查过了，本桌草稿和资料已更新。"
            else:
                if "赣菜" in text or "江西菜" in text or "鲜辣" in text or "少辣" in text:
                    tools=[("search_menu",{"name":"糖醋鲤鱼"}),("set_preferences",{"tastes":["酸甜"]}),("recommend_table",{})]
                elif "四位" in text:
                    tools=[("set_preferences",{"people":4,"budget_yuan":200,"tastes":["清淡"]}),("recommend_table",{})]
                elif "两杯" in text:
                    assert any(m["role"]=="assistant" and "更新" in m["content"] for m in messages)
                    tools=[("edit_draft",{"changes":[{"action":"add","dish_id":tea,"quantity":2}]})]
                elif "汤底" in text:
                    tools=[("search_evidence",{"dish_id":fish,"question":"配料和汤底"})]
                else:
                    answer="晚上好，今天想吃些什么？"
            self.send_response(200)
            self.send_header("Content-Type","text/event-stream")
            self.end_headers()
            if tools:
                delta={"tool_calls":[{"index":i,"id":f"tool_{i}","type":"function",
                    "function":{"name":name,"arguments":json.dumps(args,ensure_ascii=False)}} for i,(name,args) in enumerate(tools)]}
                self.wfile.write(f"data: {json.dumps({'choices':[{'delta':delta}]})}\n\n".encode())
            else:
                for chunk in (answer[:4],answer[4:]):
                    line=json.dumps({"choices":[{"delta":{"content":chunk}}]},ensure_ascii=False)
                    self.wfile.write(f"data: {line}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")
            calls_seen.append(text)

    identity=verify_guest("Bearer "+token,include_identity=True)
    with ThreadingHTTPServer(("127.0.0.1",0),Endpoint) as server:
        thread=Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            with patch.dict("os.environ",{"MODEL_BASE_URL":f"http://127.0.0.1:{server.server_port}/v1",
                                         "MODEL_API_KEY":"test-only","MODEL_NAME":"test-adapter"}):
                chunks=[]
                def ask(text,request_id=None):
                    return respond(identity,Ask(text=text,request_id=request_id or uuid4().hex),
                                   lambda name,data:chunks.append(data) if name=="delta" else None)
                assert ask("晚上好")["effects"]==[] and "晚上好" in "".join(chunks)
                first=ask("我们四位，预算两百")
                assert first["mode"]=="MODEL" and len(first["result"]["options"])==3,first
                assert [e["tool"] for e in first["effects"]]==["set_preferences","recommend_table"],first
                key=uuid4().hex
                second=ask("再加两杯无糖乌龙茶",key)
                assert second["result"]["items"][0]["quantity"]==2
                assert ask("再加两杯无糖乌龙茶",key)==second
                refs=ask("西湖醋鱼的汤底和配料")["result"]["evidence"]
                assert refs and refs[0]["evidence_ref"]
                for query in ("我要吃赣菜", "我对甲鱼过敏，想吃江西菜", "换成鲜辣", "口味改成少辣"):
                    reply=ask(query)
                    cards=[e for e in reply["effects"] if e["tool"] in ("search_menu","recommend_table")]
                    assert len(cards)==1 and cards[0]["tool"]=="recommend_table",reply
                    plan=cards[0]["result"]
                    assert plan["options"] and all(r["cuisine"]=="赣菜" for r in plan["options"]),plan
                    if "过敏" in query or "换成" in query or "改成" in query:
                        assert all(r["dish_code"]!="GAN-05" for r in plan["options"])
                    if "鲜辣" in query:
                        assert "香辣" in plan["options"][0]["taste_groups"],plan
                    if "少辣" in query:
                        assert plan["context"]["avoid_spicy"] and plan["context"]["taste_ids"]!=[],plan
                with transaction() as db:
                    from app.services.orders import visit_state
                    state=visit_state(db,identity["id"])
                assert state["visit"]["preferred_cuisine"]=="赣菜"
                assert {"code":"SOFTSHELL_TURTLE","kind":"ALLERGY"} in state["visit"]["exclusions"]
                assert ask("断线测试")["mode"]=="FALLBACK"
                assert len(history(identity))==9
                assert calls_seen.count("再加两杯无糖乌龙茶")==2
        finally:
            server.shutdown()
    print("Mock DeepSeek SSE, no-tool chat, multi-tool feedback, history, RAG, retry and 503 fallback passed.",flush=True)
