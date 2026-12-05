<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import SignIn from '../components/SignIn.vue'
import { api, ApiError, errorText, money } from '../api/client'
import type { MemberProfile, TasteGroup } from '../types/restaurant'
import { discountName, discountRate } from '../types/restaurant'

const token=ref(localStorage.getItem('restaurantMember') || '')
const profile=ref<MemberProfile|null>(null)
const tasteGroups=ref<TasteGroup[]>([])
const isDemo=ref(false)
const notice=ref('')
const passwordOpen=ref(false)
const oldPassword=ref('')
const newPassword=ref('')
const passwordNotice=ref('')
const changingPassword=ref(false)

const maskedPhone=computed(()=>{
  const phone=profile.value?.phone
  return phone ? phone.replace(/(\d{3})\d{4}(\d{4})/,'$1****$2') : '贵宾会员'
})
const savedTasteNames=computed(()=>{
  const ids=new Set(profile.value?.taste_ids || [])
  return tasteGroups.value.filter(g=>g.taste_ids.some(id=>ids.has(id))).map(g=>g.name)
})
const totalSavedFen=computed(()=>profile.value?.history.reduce((sum,m)=>sum+(m.bill?.discount_fen || 0),0) || 0)

async function loadGroups() {
  if(tasteGroups.value.length && isDemo.value) return
  const catalog=await api<{taste_groups?:TasteGroup[];demo?:boolean}>('/catalog').catch(()=>({taste_groups:[] as TasteGroup[],demo:false}))
  tasteGroups.value=catalog.taste_groups || []
  isDemo.value=Boolean(catalog.demo)
}
async function load(value:string) {
  try {
    profile.value=await api<MemberProfile>('/member/profile',{token:value})
    token.value=value
    localStorage.setItem('restaurantMember',value)
    notice.value=''
    void loadGroups()
  } catch(e) {
    if(e instanceof ApiError && e.status===401) {
      if(token.value===value) token.value=''
      if(localStorage.getItem('restaurantMember')===value) localStorage.removeItem('restaurantMember')
    }
    notice.value=errorText(e)
  }
}
async function changePassword() {
  if(changingPassword.value) return
  changingPassword.value=true
  passwordNotice.value=''
  try {
    await api('/auth/member/password',{method:'POST',token:token.value,body:{old_password:oldPassword.value,new_password:newPassword.value}})
    oldPassword.value=''
    newPassword.value=''
    passwordNotice.value='登录密码已更新，下次请使用新密码登录。'
    passwordOpen.value=false
  } catch(e) {
    passwordNotice.value=errorText(e)
  } finally {
    changingPassword.value=false
  }
}
async function leave() {
  const old=token.value
  token.value=''
  profile.value=null
  passwordOpen.value=false
  passwordNotice.value=''
  if(old && localStorage.getItem('restaurantMember')===old) localStorage.removeItem('restaurantMember')
  await api('/auth/logout',{method:'POST',token:old}).catch(()=>{})
}
onMounted(()=>{
  void loadGroups()
  if(token.value) void load(token.value)
})
</script>

<template>
  <section class="member-entry">
    <div class="member-photo">
      <img src="/images/dishes/YUE-01.jpg" alt="白切鸡">
      <div><h1>欢迎回来</h1><p>把喜欢的口味与账单记忆留到下一餐。</p></div>
    </div>
    <div class="member-body stack">
      <p v-if="notice" class="notice" role="status">{{ notice }}</p>
      <template v-if="!profile">
        <div class="member-rates"><div><strong>8.8 折</strong><span>会员每桌</span></div><div><strong>7.9 折</strong><span>每周二会员日</span></div></div>
        <p class="meta">普通顾客每周二 9 折、其余营业日原价；会员支持跨餐保存口味与历史账单。</p>
        <SignIn role="MEMBER" title="会员登录" @signed-in="load" />
      </template>
      <div v-else class="panel stack">
        <div class="row between wrap">
          <div>
            <h2>我的餐单</h2>
            <p class="meta">{{ maskedPhone }} · 享会员 8.8 折 / 周二 7.9 折<span v-if="totalSavedFen"> · 累计已省 {{ money(totalSavedFen) }}</span></p>
          </div>
          <button class="secondary small" @click="leave">退出登录</button>
        </div>
        <div v-if="savedTasteNames.length" class="row wrap member-tastes">
          <span class="meta">已存口味偏好：</span>
          <span v-for="t in savedTasteNames" :key="t" class="tag">{{ t }}</span>
        </div>
        <p v-if="!profile.history.length" class="meta">关台后可以在这里查看历史餐单。</p>
        <article v-for="meal in profile.history" :key="meal.id" class="history-card">
          <div class="row between wrap">
            <b>{{ meal.display_name }} · {{ meal.closed_at.slice(0,10) }}</b>
            <strong>{{ money(meal.total_fen) }}</strong>
          </div>
          <p v-if="meal.bill" class="meta">
            原价 {{ money(meal.bill.subtotal_fen) }} · {{ discountName[meal.bill.discount_kind] }} {{ discountRate(meal.bill) }}
            <span v-if="meal.bill.discount_fen">（已省 {{ money(meal.bill.discount_fen) }}）</span>
          </p>
          <div v-if="meal.batches?.length" class="row wrap history-dishes">
            <span v-for="item in meal.batches.flatMap(b=>b.items)" :key="item.id" class="tag">
              {{ item.name }} × {{ item.quantity }}
            </span>
          </div>
        </article>
        <p v-if="passwordNotice" class="notice" role="status">{{ passwordNotice }}</p>
        <div class="row between wrap">
          <RouterLink :to="{path:'/order',query:{member:'1'}}" class="site-cta">前往点餐助手 ↗</RouterLink>
          <button type="button" class="link" @click="passwordOpen=!passwordOpen">{{ passwordOpen ? '收起改密' : '修改登录密码' }}</button>
        </div>
        <form v-if="passwordOpen" class="stack password-form" @submit.prevent="changePassword">
          <label>原密码<input v-model="oldPassword" required type="password" autocomplete="current-password"></label>
          <label>新密码<input v-model="newPassword" required minlength="6" type="password" autocomplete="new-password" placeholder="至少 6 位"></label>
          <button class="secondary small" type="submit" :disabled="changingPassword">保存新密码</button>
        </form>
      </div>
      <RouterLink v-if="!profile" to="/order" class="link">直接点餐 ↗</RouterLink>
      <div v-if="isDemo && !profile" class="demo-portal-guide">
        <strong>全端演示快捷入口 & 工作台账号指引</strong>
        <div class="demo-portal-rows">
          <div>
            <span>前厅工作台</span>
            <small>账号 <code>staff</code> / <code>staff2</code> · 密码 <code>table-demo-2026</code></small>
            <RouterLink to="/staff">进入前厅 →</RouterLink>
          </div>
          <div>
            <span>后厨看板</span>
            <small>账号 <code>kitchen</code> / <code>chef</code> · 密码 <code>table-demo-2026</code></small>
            <RouterLink to="/kitchen">进入后厨 →</RouterLink>
          </div>
          <div>
            <span>点餐助手页</span>
            <small>免密直接入桌 <code>DEMO-GUEST</code> / <code>DEMO-FLOOR</code> / <code>DEMO-BILL</code></small>
            <RouterLink to="/order">进入点餐 →</RouterLink>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.member-entry{display:grid;grid-template-columns:1.25fr .85fr;max-width:1040px;gap:25px;margin:0 auto;align-items:stretch;background:#fffcf5;border:1px solid #e9dfcb;border-radius:24px;padding:17px;box-shadow:0 21px 69px #3a2d1612}
.member-photo{position:relative;min-height:400px;overflow:hidden;border-radius:21px;isolation:isolate;display:flex;align-items:end;padding:35px;color:#fff;background:#241b16}
.member-photo img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;z-index:-2}
.member-photo::after{content:"";position:absolute;inset:0;background:linear-gradient(0deg,#14140dda,transparent 68%);z-index:-1}
.member-photo h1{font-family:Georgia,"Songti SC","SimSun",serif;color:#faf2de;letter-spacing:.05em}
.member-photo p{margin-top:9px;color:#fff4de}
.member-body{align-content:center;padding:14px 14px 14px 0}
.member-body .sign-in{max-width:none;background:none;border:0;padding:5px 0}
.member-rates{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:9px}
.member-rates div{display:grid;gap:3px;padding:11px 13px;border-radius:10px;background:#f4e9d3;border:1px solid #e9dbbb;color:#563f24}
.member-rates strong{font-size:1.18rem;font-family:Georgia,"Songti SC","SimSun",serif;white-space:nowrap}
.member-rates span{font-size:.73rem}
.history-card{display:grid;gap:6px;padding:10px 12px;border:1px solid #ece3cf;border-radius:10px;background:#fffdfa}
.history-dishes,.member-tastes{gap:5px;align-items:center}
.password-form{padding-top:8px;border-top:1px solid #ece3cf}
.demo-portal-guide{margin-top:6px;padding:12px 14px;border-radius:12px;background:#faf5e8;border:1px solid #e5d8bd;display:grid;gap:8px;font-size:.8rem}
.demo-portal-guide strong{color:#583e1f;font-size:.86rem}
.demo-portal-rows{display:grid;gap:6px}
.demo-portal-rows div{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;padding:6px 8px;border-radius:8px;background:#fffdf8;border:1px solid #ebe2cf}
.demo-portal-rows span{font-weight:750;color:#2c2419}
.demo-portal-rows small{color:#665a47}
.demo-portal-rows code{background:#f3ede0;padding:1px 4px;border-radius:4px;color:#933519}
.demo-portal-rows a{color:#b84c28;font-weight:700;text-decoration:none}
@media(max-width:690px){.member-entry{grid-template-columns:1fr;gap:15px;padding:10px}.member-photo{min-height:215px;padding:23px}.member-body{padding:5px 10px 10px}}
</style>
