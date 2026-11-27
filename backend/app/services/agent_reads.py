from app.db import all_rows, one
from app.services.menu import dish_evidence
from app.services.orders import visit_state


def read_tool(db,sid,text,tool,args,mode):
    if tool=="read_dish_evidence":
        dishes=all_rows(db,"SELECT id,name FROM dish ORDER BY CHAR_LENGTH(name) DESC")
        dish=next((x for x in dishes if x["id"]==args.get("dish_id") or x["name"] in text or x["name"]==args.get("dish_name")),None)
        if not dish:
            return {"tool":tool,"mode":mode,"text":"你想查哪道菜的来源？可以输入完整菜名。"}
        order_item_id = args.get("order_item_id")
        if not order_item_id and (args.get("historical") or any(word in text for word in ("之前点", "已点", "已确认", "首单", "旧订单", "历史批次"))):
            state = visit_state(db,sid)
            confirmed = [b for b in state["batches"] if b["status"] == "CONFIRMED"]
            if "首单" in text:
                confirmed = confirmed[-1:]
            order_item_id = next((item["id"] for batch in confirmed for item in batch["items"]
                                  if item["dish_id"] == dish["id"]), None)
            if order_item_id is None:
                return {"tool":tool,"mode":mode,"text":"本桌已确认的餐单里没有这道菜。"}
        result=dish_evidence(db,sid,dish["id"],order_item_id,question=text)
        answer=f'{dish["name"]}的资料如下。' if result["status"]=="VERIFIED" else f'{dish["name"]}的这项资料未登记。'
        return {"tool":tool,"mode":mode,"text":answer,"result":result}
    if tool=="read_meal_status":
        state=visit_state(db,sid)
        states = {"QUEUED":"待制作","COOKING":"制作中","READY":"待上菜","SERVED":"已送达",
                  "CANCELLED":"已撤销","ABORTED":"制作终止"}
        lines = [f'{item["name"]} · {states[item["kitchen_state"]]}' for batch in state["batches"]
                 if batch["status"] == "CONFIRMED" for item in batch["items"] if item["kitchen_state"] in states]
        waiting = sum(b["status"] == "SUBMITTED" for b in state["batches"])
        if waiting:
            lines.append(f"待前厅确认 {waiting} 批")
        service = sum(r["status"] == "PENDING" for r in state["requests"])
        if service:
            lines.append(f"处理中桌边服务 {service} 项")
        return {"tool":tool,"mode":mode,"text":"\n".join(lines) or "本桌暂无待确认或已确认的菜品。",
                "result":{"batches":state["batches"],"requests":state["requests"]}}
    if tool=="suggest_service":
        options={"加水":"WATER","儿童椅":"CHILD_CHAIR","公筷":"SERVING_CHOPSTICKS","催菜":"REMIND_DISH"}
        name=next((k for k in options if k in text or args.get("service")==k),None)
        kind=options.get(name,"OTHER")
        rule=one(db,"""SELECT id,title,summary,evidence_ref,source_url FROM knowledge_entry
            WHERE kind='SERVICE_RULE' AND is_customer_visible AND title=%s ORDER BY id DESC LIMIT 1""",(name,)) if name else None
        message=f'{rule["summary"]}（{rule["evidence_ref"]}）' if rule else "请确认后发出桌边服务请求。"
        return {"tool":tool,"mode":mode,"text":message,"result":{"request_kind":kind,"evidence":rule}}
