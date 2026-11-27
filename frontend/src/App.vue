<script setup lang="ts">
import { watchEffect } from 'vue'
import { RouterLink, RouterView, useRoute } from 'vue-router'
import './styles/site.css'

const route=useRoute()
watchEffect(()=>{document.title=String(route.meta.title || '一桌好菜')})
</script>

<template>
  <template v-if="route.meta.workspace">
    <RouterView :key="route.fullPath" />
  </template>
  <template v-else>
    <header class="site-nav">
      <div class="site-nav-inner">
        <RouterLink to="/" class="site-wordmark" aria-label="一桌好菜首页">
          <span class="site-mark" aria-hidden="true">桌</span><span>一桌好菜</span>
        </RouterLink>
        <nav aria-label="主导航">
          <RouterLink to="/" exact-active-class="site-current">首页</RouterLink>
          <RouterLink to="/menu">菜单</RouterLink>
          <RouterLink to="/order">点餐助手</RouterLink>
        </nav>
        <div class="site-nav-actions">
          <RouterLink to="/login" class="site-login">会员登录</RouterLink>
          <RouterLink to="/order" class="site-cta">开始点餐 <span aria-hidden="true">↗</span></RouterLink>
        </div>
      </div>
    </header>
    <main :class="route.path==='/' ? 'storefront-page' : 'page site-content'">
      <RouterView />
    </main>
    <footer class="site-footer">
      <div><RouterLink to="/" class="site-footer-brand">一桌好菜</RouterLink><p>九大菜系，餐桌点餐与服务。</p></div>
      <nav aria-label="更多入口"><RouterLink to="/menu">查看菜单</RouterLink><RouterLink to="/staff">前厅工作台</RouterLink><RouterLink to="/kitchen">后厨看板</RouterLink></nav>
    </footer>
  </template>
</template>
