<script setup lang="ts">
import { onMounted, ref } from 'vue'
import SignIn from '../components/SignIn.vue'
import { api, ApiError, errorText, money } from '../api/client'

type Profile={taste_ids:number[];history:{id:number;display_name:string;total_fen:number;closed_at:string}[]}
const token=ref(localStorage.getItem('restaurantMember') || '')
const profile=ref<Profile|null>(null)
const notice=ref('')
async function load(value:string) {
  try {
    profile.value=await api<Profile>('/member/profile',{token:value})
    token.value=value
    localStorage.setItem('restaurantMember',value)
    notice.value=''
  } catch(e) {
    if(e instanceof ApiError && e.status===401) {
      if(token.value===value) token.value=''
      if(localStorage.getItem('restaurantMember')===value) localStorage.removeItem('restaurantMember')
    }
    notice.value=errorText(e)
  }
}
async function leave() {
  const old=token.value
  token.value=''
  profile.value=null
  if(old && localStorage.getItem('restaurantMember')===old) localStorage.removeItem('restaurantMember')
  await api('/auth/logout',{method:'POST',token:old}).catch(()=>{})
}
onMounted(()=>{if(token.value) void load(token.value)})
</script>

<template>
  <section class="member-entry">
    <div class="member-photo">
      <img src="/images/dishes/YUE-01.jpg" alt="白切鸡">
      <div><h1>欢迎回来</h1><p>把喜欢的口味留到下一餐。</p></div>
    </div>
    <div class="member-body stack">
      <p v-if="notice" class="notice" role="status">{{ notice }}</p>
      <template v-if="!profile">
        <div class="member-rates"><div><strong>8.8 折</strong><span>会员每桌</span></div><div><strong>7.9 折</strong><span>每周二会员日</span></div></div>
        <SignIn role="MEMBER" title="会员登录" @signed-in="load" />
      </template>
      <div v-else class="panel stack">
        <div class="row between"><h2>我的餐单</h2><button class="secondary small" @click="leave">退出登录</button></div>
        <p v-if="!profile.history.length" class="meta">关台后可以在这里查看历史餐单。</p>
        <div v-for="meal in profile.history" :key="meal.id" class="row between">
          <span>{{ meal.display_name }} · {{ meal.closed_at.slice(0,10) }}</span><strong>{{ money(meal.total_fen) }}</strong>
        </div>
        <RouterLink :to="{path:'/order',query:{member:'1'}}" class="site-cta">前往点餐助手 ↗</RouterLink>
      </div>
      <RouterLink v-if="!profile" to="/order" class="link">直接点餐 ↗</RouterLink>
    </div>
  </section>
</template>

<style scoped>
.member-entry{display:grid;grid-template-columns:1.25fr .85fr;max-width:1000px;gap:25px;margin:0 auto;align-items:stretch;background:#fffcf5;border:1px solid #e9dfcb;border-radius:24px;padding:17px;box-shadow:0 21px 69px #3a2d1612}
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
@media(max-width:690px){.member-entry{grid-template-columns:1fr;gap:15px;padding:10px}.member-photo{min-height:215px;padding:23px}.member-body{padding:5px 10px 10px}}
</style>
