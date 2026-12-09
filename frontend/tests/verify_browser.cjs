const { chromium } = require(process.env.TEST_PLAYWRIGHT_MODULE || "playwright");
const assert = require("node:assert/strict");
const { join } = require("node:path");
const { mkdirSync } = require("node:fs");

const base=process.env.TEST_WEB_URL || "http://127.0.0.1:5178";
const folder=process.env.TEST_REPORT_DIR || ".local-run";
const button=(page,name)=>page.getByRole("button",{name,exact:true});

async function run(){
  mkdirSync(folder,{recursive:true});
  const browser=await chromium.launch({executablePath:process.env.TEST_BROWSER_PATH,headless:true});
  const errors=[];
  const logs=[];
  async function page(width,height){
    const p=await browser.newPage({viewport:{width,height},reducedMotion:"reduce"});
    p.on("pageerror", e=>errors.push(e.message));
    p.on("console", m=>{ if(m.type()==="error") logs.push(m.text()); });
    return p;
  }
  async function login(p,path,name){
    await p.goto(base+path);
    await p.getByLabel("账号",{exact:true}).fill(name);
    await p.getByLabel("密码",{exact:true}).fill(process.env.DEMO_ACCOUNT_PASSWORD || "table-demo-2026");
    await button(p,"登录").click();
  }
  async function signInMember(p){
    await p.goto(base+"/login");
    await p.getByLabel("手机号",{exact:true}).fill("13800001101");
    await p.getByLabel("密码",{exact:true}).fill("001101");
    await button(p,"登录").click();
    await p.getByRole("heading",{name:"我的餐单",exact:true}).waitFor();
  }
  async function entryReady(p){
    await p.locator(".bill-entry").waitFor();
    assert.equal(await p.getByLabel("本餐码",{exact:true}).count(),0);
  }
  async function chat(p,text){
    await p.getByLabel("输入问题",{exact:true}).fill(text);
    const [response]=await Promise.all([
      p.waitForResponse(r=>r.url().endsWith("/guest/assistant/stream") && r.request().method()==="POST"),
      button(p,"发送").click(),
    ]);
    assert.ok(response.ok(),"Assistant request failed");
    await response.finished();
  }
  async function noOverflow(p,width){
    assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),width);
  }
  const front=await page(1440,1000);
  const kitchen=await page(1440,1000);
  const desktop=await page(1440,1000);
  const mobile=await page(390,844);
  try {
    const publicData=await (await desktop.request.get(base+"/api/v1/catalog")).json();
    assert.equal(publicData.dishes.length,55);
    assert.equal(publicData.dishes.filter(d=>d.menu_category==="STAPLE").length,4);
    assert.ok(publicData.dishes.every(d=>!("recipe_id" in d)));
    await desktop.goto(base);
    const picker=desktop.locator(".home-slide-button");
    await picker.last().waitFor();
    assert.equal(await picker.count(),5);
    for (let i=0;i<5;i++){
      await picker.nth(i).click();
      await desktop.waitForFunction(()=>document.querySelector(".home-hero-visual img")?.naturalWidth>0);
      assert.equal(await picker.nth(i).getAttribute("aria-pressed"),"true");
    }
    await button(desktop,"下一道特色菜").click();
    assert.equal(await picker.first().getAttribute("aria-pressed"),"true");
    await desktop.locator(".hero-pause-btn").waitFor();
    await desktop.locator(".hero-arrow-btn").last().click();
    assert.equal(await picker.nth(1).getAttribute("aria-pressed"),"true");
    await picker.first().click();
    await desktop.waitForFunction(() => {
      const first = document.querySelectorAll(".home-hero-visual img")[0];
      return Boolean(first && getComputedStyle(first).opacity === "1");
    });
    const heroClarity = await desktop.evaluate(() => {
      window.scrollTo(0, 0);
      const stage = document.querySelector(".hero-stage");
      const backdrop = document.querySelector(".hero-backdrop.home-hero-visual");
      const activeImg = document.querySelector(".home-hero-visual img.is-active");
      const scrim = document.querySelector(".hero-scrim");
      const box = backdrop ? backdrop.getBoundingClientRect() : null;
      const stageBox = stage ? stage.getBoundingClientRect() : null;
      const rightFoodHit = stageBox ? document.elementFromPoint(stageBox.left + stageBox.width * 0.72, stageBox.top + stageBox.height * 0.45) : null;
      return {
        hasScrim: Boolean(scrim),
        fullBleedWidth: box ? box.width : 0,
        fullBleedHeight: box ? box.height : 0,
        rightHit: rightFoodHit ? rightFoodHit.tagName + "." + rightFoodHit.className : "null",
        rightFoodUnobstructed: Boolean(rightFoodHit && rightFoodHit.closest(".hero-stage") && !rightFoodHit.closest(".hero-copy")),
        imgVisible: Boolean(activeImg && getComputedStyle(activeImg).opacity === "1"),
      };
    });
    assert.ok(!heroClarity.hasScrim && heroClarity.fullBleedWidth >= 1200 && heroClarity.fullBleedHeight >= 450, JSON.stringify(heroClarity));
    assert.ok(heroClarity.rightFoodUnobstructed && heroClarity.imgVisible, JSON.stringify(heroClarity));
    const cuisines=desktop.getByRole("button",{name:/^[赣川粤湘苏浙鲁闽徽]菜$/,exact:false});
    assert.equal(await cuisines.count(),9);
    await button(desktop,"赣菜").click();
    assert.equal(await desktop.locator(".home-dish-card").count(),5);
    const featuredLink=await desktop.locator(".home-dish-card .home-dish-link").first().getAttribute("href");
    assert.match(featuredLink,/^\/dish\/\d+$/);
    await desktop.locator(".hero-cat-btn").first().hover();
    await desktop.locator(".hero-cat-flyout").waitFor();
    await desktop.waitForFunction(() => {
      const el = document.querySelector(".hero-cat-flyout");
      return Boolean(el && getComputedStyle(el).opacity === "1");
    });
    const flyoutTopHit = await desktop.evaluate(() => {
      const box = document.querySelector(".hero-cat-flyout").getBoundingClientRect();
      const hit = document.elementFromPoint(box.left + box.width * 0.45, box.top + box.height * 0.45);
      return Boolean(hit && hit.closest(".hero-cat-flyout"));
    });
    assert.ok(flyoutTopHit, "Category flyout must stack cleanly above hero headline/buttons");
    await desktop.screenshot({path:join(folder,"homepage-flyout.png")});
    await desktop.mouse.move(10, 420);
    await desktop.waitForTimeout(160);
    await desktop.locator(".nav-cart-pill").click();
    await desktop.locator(".global-cart-drawer").waitFor();
    await desktop.locator(".gcart-close").click();
    await desktop.locator(".mega-trigger").first().hover();
    await desktop.locator(".mega-dropdown").waitFor();
    await desktop.mouse.move(10, 420);
    await desktop.waitForTimeout(220);
    await button(desktop,"全部").click();
    await noOverflow(desktop,1440);
    await desktop.screenshot({path:join(folder,"homepage-desktop.png"),fullPage:true});
    await desktop.locator(".home-dish-card .home-dish-link").first().click();
    await desktop.waitForURL("**/dish/*");
    await desktop.locator(".detail-price-box").waitFor();
    const modChip = desktop.locator(".mod-chip").filter({ hasText: /\+¥/ }).first();
    if (await modChip.count()) {
      await modChip.click();
      await desktop.locator(".mod-delta-tag").waitFor();
    }
    await desktop.getByRole("button",{name:"+ 少油少盐"}).click();
    assert.match(await desktop.locator(".note-input").inputValue(),/少油少盐/);
    await desktop.screenshot({path:join(folder,"dish-detail-desktop.png")});
    await desktop.goto(base);
    await desktop.locator(".home-slide-button").last().waitFor();
    await mobile.goto(base);
    await mobile.locator(".home-slide-button").last().waitFor();
    await noOverflow(mobile,390);
    await mobile.screenshot({path:join(folder,"homepage-mobile.png")});
    await desktop.locator(".home-activity").first().click();
    await desktop.waitForURL("**/order?prompt=*");
    await desktop.waitForFunction(()=>document.querySelector("textarea")?.value.includes("赣"));
    assert.equal(await desktop.locator(".site-nav").count(),0);
    assert.equal(await desktop.locator(".home-hero-visual").count(),0);
    await desktop.screenshot({path:join(folder,"agent-entry-desktop.png")});

    await desktop.goto(base+"/login");
    await desktop.getByText("13800001103").waitFor();
    await desktop.getByText("全端演示快捷入口").waitFor();
    await signInMember(desktop);
    await button(desktop,"退出登录").click();
    await desktop.goto(base+"/order");
    await desktop.getByRole("link",{name:/DEMO-FLOOR/}).waitFor();
    await desktop.locator(".conversation-head").getByRole("button",{name:"开始点餐",exact:true}).click();
    await entryReady(desktop);
    await button(desktop,"绑定手机号").click();
    await desktop.getByLabel("手机号",{exact:true}).fill("13800001109");
    await desktop.getByRole("dialog").getByRole("button",{name:"绑定手机号",exact:true}).click();
    await desktop.getByText("手机号已绑定本餐。",{exact:true}).waitFor();

    await front.goto(base+"/staff");
    await front.getByText(/staff2/).first().waitFor();
    await login(front,"/staff","staff");
    await front.screenshot({path:join(folder,"staff-after-login.png")});
    assert.equal(await front.locator(".site-nav").count(),0);
    const table=front.locator(".ticket").filter({has:front.getByText("01 桌",{exact:true})});
    await table.waitFor();
    await button(table,"打开餐桌").click();
    await button(table,"餐桌二维码").click();
    assert.match(await front.getByRole("img",{name:"T01 入桌二维码"}).getAttribute("src"),/^data:image\/png;base64/);
    const qrLink=await front.getByRole("link",{name:"打开点餐页",exact:true}).getAttribute("href");
    assert.match(qrLink,/invite=[0-9]+\.[0-9a-f]{64}$/);
    await button(front,"关闭").click();
    await kitchen.goto(base+"/kitchen");
    await kitchen.getByText("chef").waitFor();
    await login(kitchen,"/kitchen","kitchen");
    assert.equal(await kitchen.locator(".site-nav").count(),0);

    await mobile.goto(qrLink);
    await entryReady(mobile);
    await chat(desktop,"四人，预算约 200 元，想吃清淡些");
    const options=desktop.locator(".order-suggestions .dish-card");
    await options.first().waitFor({timeout:12000});
    assert.equal(await options.count(),3);
    await desktop.waitForFunction(()=>[...document.querySelectorAll(".order-suggestions img")].every(x=>x.complete&&x.naturalWidth>0));
    await chat(desktop,"朋友也想吃香辣，给这桌加上香辣推荐");
    await desktop.waitForFunction(()=>{
      const text=document.querySelector(".current-preferences")?.textContent || "";
      return text.includes("清淡") && text.includes("香辣");
    });
    assert.match(await desktop.locator(".conversation-title small").innerText(),/4 人/);
    const previous=desktop.getByRole("button",{name:/查看这轮菜品/}).first();
    await previous.click();
    assert.equal(await desktop.locator(".workspace-dishes").count(),2);
    assert.equal(await desktop.locator(".workspace-dishes").first().locator(".dish-position").count(),0);
    await desktop.getByRole("button",{name:/收起这轮菜品/}).first().click();
    const jump=desktop.getByRole("button",{name:/跳到最新/});
    if(await jump.isVisible()) await jump.click();
    await noOverflow(desktop,1440);
    await desktop.screenshot({path:join(folder,"agent-recommendations.png")});
    await chat(desktop,"我要吃赣菜");
    await options.first().waitFor();
    await desktop.waitForFunction(()=>document.querySelector(".current-preferences")?.textContent.includes("赣菜"));
    assert.equal(await desktop.locator(".workspace-dishes").count(),1);
    assert.equal(await options.count(),3);
    assert.ok((await options.locator(".meta").allTextContents()).every(text=>text.startsWith("赣菜")));
    const positions=await options.evaluateAll(cards=>cards.map(card=>card.getBoundingClientRect().top));
    assert.equal(new Set(positions).size,1);
    await desktop.screenshot({path:join(folder,"gan-recommendations.png")});
    await chat(desktop,"口味换成香辣");
    await desktop.waitForFunction(()=>document.querySelector(".current-preferences")?.textContent.includes("香辣"));
    await chat(desktop,"口味改成清淡，不要辣");
    await desktop.waitForFunction(()=>document.querySelector(".current-preferences")?.textContent.includes("少辣"));
    assert.ok((await options.locator(".meta").allTextContents()).every(text=>text.startsWith("赣菜")));
    await desktop.locator(".current-preferences").click();
    const preferences=desktop.getByRole("dialog");
    assert.equal(await preferences.locator(".taste-options button").count(),7);
    await preferences.getByLabel("少辣优先",{exact:true}).uncheck();
    const mildTaste=button(preferences,"清淡");
    const spicyTaste=button(preferences,"香辣");
    assert.equal(await mildTaste.getAttribute("aria-pressed"),"true");
    await spicyTaste.click();
    assert.equal(await mildTaste.getAttribute("aria-pressed"),"true");
    assert.equal(await spicyTaste.getAttribute("aria-pressed"),"true");
    await preferences.getByRole("button",{name:"保存偏好",exact:true}).click();
    await desktop.waitForFunction(()=>{
      const text=document.querySelector(".current-preferences")?.textContent || "";
      return text.includes("清淡") && text.includes("香辣");
    });
    await options.first().waitFor();
    await desktop.reload();
    await options.first().waitFor();
    await chat(desktop,"西湖醋鱼的采购批次");
    const source=desktop.locator(".workspace-evidence summary").filter({hasText:"西湖醋鱼"});
    await source.click();
    await desktop.getByText(/DEMO-(?:\d{4}|VERIFY-B)/).first().waitFor();
    await chat(desktop,"点一份豆腐");
    await desktop.locator('[aria-label="澄清候选菜品"] .dish-position').first().waitFor();
    await desktop.locator(".composer-shortcuts button").filter({hasText:/选第1道/}).waitFor();

    await noOverflow(mobile,390);
    await chat(mobile,"我对甲鱼过敏，想吃赣菜");
    const mobileCards=mobile.locator(".workspace-dishes .dish-card");
    await mobileCards.first().waitFor();
    assert.equal(await mobileCards.count(),3);
    assert.ok((await mobileCards.locator("h3").allTextContents()).every(text=>!text.includes("甲鱼")));
    const rail=mobile.locator(".workspace-dishes");
    assert.ok(await rail.evaluate(node=>node.scrollWidth>node.clientWidth));
    const mobilePositions=await mobileCards.evaluateAll(cards=>cards.map(card=>card.getBoundingClientRect().top));
    assert.equal(new Set(mobilePositions).size,1);
    await noOverflow(mobile,390);
    await mobile.screenshot({path:join(folder,"agent-mobile.png")});
    const chosen=(await mobileCards.nth(1).locator("h3").innerText()).trim();
    await chat(mobile,"第二道加两份");
    await mobile.getByRole("region",{name:"餐单结果"}).last().getByText(chosen+" × 2",{exact:true}).waitFor();
    await mobile.locator(".composer-draft-bar").getByText("待送厨 2 份").waitFor();
    await mobile.locator(".composer-draft-bar .draft-toggle").click();
    await mobile.locator(".composer-draft-expanded").waitFor();
    await mobile.locator(".composer-draft-bar .draft-toggle").click();
    await chat(mobile,"清空草稿");
    await mobile.getByRole("region",{name:"餐单结果"}).last().getByText(chosen+" × 2",{exact:true}).waitFor();
    const [confirmClear]=await Promise.all([
      mobile.waitForResponse(r=>r.url().endsWith("/guest/assistant/stream") && r.request().method()==="POST"),
      mobile.getByRole("button",{name:"确认清空草稿",exact:true}).last().click(),
    ]);
    assert.ok(confirmClear.ok(),"Confirm clear failed");
    await confirmClear.finished();
    await chat(mobile,"撤销刚才的操作");
    const draftEffect=mobile.getByRole("region",{name:"餐单结果"}).last();
    await draftEffect.getByText(chosen+" × 2",{exact:true}).waitFor();
    await mobile.getByRole("link",{name:"菜单",exact:true}).click();
    await mobile.waitForURL(url=>url.pathname==="/menu");
    await mobile.locator(".menu-tastes button").first().waitFor();
    assert.equal(await mobile.locator(".menu-tastes button").count(),8);
    await mobile.locator(".menu-tastes button").filter({hasText:"香辣"}).click();
    await mobile.getByLabel("搜索菜名").fill("麻婆豆腐");
    await mobile.getByRole("heading",{name:"麻婆豆腐",exact:true}).waitFor();
    assert.equal(await mobile.locator(".dish-card .tag").filter({hasText:/^香辣$/}).count(),1);
    assert.equal(await mobile.locator(".dish-card .tag").filter({hasText:/^麻辣$/}).count(),0);
    await mobile.getByRole("link",{name:/回点餐助手/}).click();
    await entryReady(mobile);
    await chat(mobile,"确认下单");
    const orderReview=mobile.getByRole("region",{name:"餐单结果"}).last();
    await orderReview.getByText(chosen+" × 2",{exact:true}).waitFor();
    const guestPrice=new Intl.DateTimeFormat("en-US",{timeZone:"Asia/Shanghai",weekday:"short"}).format(new Date())==="Tue"
      ? /周二顾客优惠.*9\s*折/ : /普通顾客.*原价/;
    await button(orderReview,"查看当前餐单").click();
    const cart=mobile.getByRole("dialog");
    await cart.getByText(guestPrice).first().waitFor();
    await mobile.screenshot({path:join(folder,"guest-discount.png")});
    await button(cart,"关闭").click();
    await cart.waitFor({state:"hidden"});
    assert.equal(await kitchen.getByRole("heading",{name:chosen,exact:false}).count(),0);
    const start=Date.now();
    const [order]=await Promise.all([
      mobile.waitForResponse(response=>response.url().endsWith("/guest/orders") && response.request().method()==="POST"),
      button(orderReview,"确认下单").click(),
    ]);
    assert.equal((await order.json()).status,"CONFIRMED");
    await kitchen.bringToFront();
    await kitchen.getByRole("heading",{name:chosen,exact:false}).waitFor({timeout:8000});
    const delay=Date.now()-start;
    assert.ok(delay<5000,"Kitchen propagation "+delay);
    assert.equal(await button(front,"处理旧单并送厨房").count(),0);
    await chat(mobile,"帮我催菜，催一下"+chosen);
    await button(mobile,"确认催菜").click();
    await kitchen.bringToFront();
    await kitchen.getByText("顾客催菜",{exact:true}).waitFor({timeout:8000});
    await front.bringToFront();
    await button(front,"完成").click({timeout:12000});
    await chat(mobile,"再来一杯无糖乌龙茶");
    await mobile.getByRole("region",{name:"餐单结果"}).last().getByText("无糖乌龙茶 × 1",{exact:true}).waitFor();
    await chat(mobile,"确认下单");
    const [extraOrder]=await Promise.all([
      mobile.waitForResponse(response=>response.url().endsWith("/guest/orders") && response.request().method()==="POST"),
      button(mobile.getByRole("region",{name:"餐单结果"}).last(),"确认下单").click(),
    ]);
    assert.equal((await extraOrder.json()).status,"CONFIRMED");
    await kitchen.bringToFront();
    await kitchen.getByRole("heading",{name:/无糖乌龙茶/}).waitFor({timeout:8000});
    await kitchen.locator(".ops-sla-badge").first().waitFor();
    await kitchen.getByRole("button",{name:"饮品茶吧",exact:true}).click();
    await kitchen.getByRole("heading",{name:/无糖乌龙茶/}).waitFor();
    await kitchen.getByRole("button",{name:"全部档口",exact:true}).click();
    await front.screenshot({path:join(folder,"staff-desktop.png")});
    await kitchen.screenshot({path:join(folder,"kitchen-desktop.png")});
    for(const name of [chosen,"无糖乌龙茶"]){
      await kitchen.bringToFront();
      const card=kitchen.locator(".ticket").filter({has:kitchen.getByRole("heading",{name,exact:false})});
      await button(card,"开始制作").click();
      await button(card,"制作完成").click();
      await front.bringToFront();
      const delivered=button(front.locator(".ticket-item").filter({hasText:name}),"已送达");
      await delivered.click({timeout:12000});
      await delivered.waitFor({state:"hidden"});
    }
    await chat(mobile,"买单");
    await mobile.getByRole("region",{name:"账单结果"}).last().locator(".checkout-ledger").getByText("本桌统一应付").waitFor();
    await button(mobile.getByRole("region",{name:"账单结果"}).last(),"通知前台结账").click();
    await mobile.getByRole("region",{name:"账单结果"}).getByText(/已通知前台来结账/).last().waitFor();
    await button(mobile.getByRole("region",{name:"账单结果"}).last(),"取消结账通知").click();
    await button(mobile.getByRole("region",{name:"账单结果"}).last(),"通知前台结账").click();
    await mobile.getByRole("region",{name:"账单结果"}).getByText(/已通知前台来结账/).last().waitFor();
    await front.bringToFront();
    await front.getByText("请求结账",{exact:true}).waitFor({timeout:12000});
    await front.getByText(guestPrice).first().waitFor();
    await button(front,"核单关台").click();
    await front.getByRole("dialog").getByText("本餐应收",{exact:true}).waitFor();
    await front.screenshot({path:join(folder,"payment-discount.png")});
    await button(front,"确认已收款并关台").click();
    await front.getByText(/已记录收款.*已关台/).waitFor();
    await button(front,"营收账单").click();
    await button(front,"营收账单").click();
    await front.getByText("实收营收总额",{exact:true}).waitFor();
    await button(front,"AI 引擎配置").click();
    await front.getByText("AI 对话引擎配置",{exact:true}).waitFor();
    assert.equal(await front.getByLabel(/接口 Base URL/).inputValue(),"https://api.deepseek.com/v1");
    assert.equal(await front.getByLabel("模型名称").inputValue(),"deepseek-chat");
    await button(front,"餐桌与服务").click();
    await mobile.getByText(/本餐已结束.*已清除/).waitFor({timeout:12000});
    assert.equal(await mobile.evaluate(()=>localStorage.getItem("restaurantGuest")),null);
    await signInMember(desktop);
    await desktop.getByRole("link",{name:/前往点餐助手/}).click();
    await desktop.getByRole("dialog").getByRole("button",{name:"开始点餐",exact:true}).click();
    await entryReady(desktop);
    await desktop.locator(".rail-rate").filter({hasText:/8\.8\s*折|7\.9\s*折/}).waitFor();
    await desktop.getByRole("dialog").waitFor({state:"hidden"});
    await desktop.screenshot({path:join(folder,"member-entry.png")});

    // Verify GlobalCartDrawer submit sends required request_id (no 422) from /menu
    await desktop.goto(base+"/menu");
    await desktop.getByLabel("搜索菜名").fill("无糖乌龙茶");
    await desktop.getByRole("heading",{name:"无糖乌龙茶",exact:true}).waitFor();
    const [menuDraft]=await Promise.all([
      desktop.waitForResponse(r=>r.url().endsWith("/guest/draft") && r.request().method()==="PUT"),
      desktop.locator(".dish-card button").filter({hasText:/^加菜$|选择这道|＋/}).first().click(),
    ]);
    assert.equal(menuDraft.status(),200);
    await desktop.locator(".nav-cart-pill").click();
    const globalCart=desktop.locator(".global-cart-drawer");
    await globalCart.waitFor();
    const [drawerSubmit]=await Promise.all([
      desktop.waitForResponse(r=>r.url().endsWith("/guest/orders") && r.request().method()==="POST"),
      globalCart.getByRole("button",{name:"立即提交下单",exact:true}).click(),
    ]);
    assert.equal(drawerSubmit.status(),200);
    await desktop.locator(".gcart-close").click();

    // Verify 390px mobile /kitchen and /staff (staff manager + staff2 clerk RBAC hiding)
    const kitchenMobile=await page(390,844);
    await login(kitchenMobile,"/kitchen","kitchen");
    await button(kitchenMobile,"全部档口").waitFor();
    await noOverflow(kitchenMobile,390);
    await kitchenMobile.close();

    const staffMobile=await page(390,844);
    await login(staffMobile,"/staff","staff2");
    await staffMobile.getByText(/前厅协作（staff2）/).waitFor();
    assert.equal(await button(staffMobile,"菜单与供餐").count(),0);
    assert.equal(await button(staffMobile,"营收账单").count(),0);
    assert.equal(await button(staffMobile,"AI 引擎配置").count(),0);
    assert.equal(await button(staffMobile,"重置演示场景").count(),0);
    await noOverflow(staffMobile,390);
    await button(staffMobile,"退出").click();
    await staffMobile.getByLabel("账号",{exact:true}).fill("staff");
    await staffMobile.getByLabel("密码",{exact:true}).fill(process.env.DEMO_ACCOUNT_PASSWORD || "table-demo-2026");
    await button(staffMobile,"登录").click();
    await staffMobile.getByText(/前厅主管（staff）/).waitFor();
    assert.equal(await button(staffMobile,"AI 引擎配置").count(),1);
    await noOverflow(staffMobile,390);
    await staffMobile.close();

    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({mobile_width:390,desktop_width:1440,featured_dishes:5,cuisines:9,kitchen_visibility_ms:delay,errors:0}));
  } catch (err) {
    const diag = {
      url: desktop?.url?.(),
      status: await desktop?.locator(".workspace-status").allTextContents().catch(() => []),
      turns: await desktop?.locator(".dialogue-turn").allTextContents().catch(() => []),
      cards: await desktop?.locator(".order-suggestions .dish-card").count().catch(() => -1),
      prefs: await desktop?.locator(".current-preferences").textContent().catch(() => null),
      formErr: await desktop?.locator(".sign-in .error, .sign-in button.primary").allTextContents().catch(() => []),
      logs,
      errors,
    };
    console.error("BROWSER_DIAG:", JSON.stringify(diag));
    throw err;
  } finally {
    await browser.close();
  }
}
run().catch(e=>{console.error(e);process.exitCode=1});
