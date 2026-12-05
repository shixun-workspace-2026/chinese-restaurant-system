<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { RouterLink, RouterView, useRoute } from 'vue-router'
import GlobalCartDrawer from './components/GlobalCartDrawer.vue'
import QuickFloatDock from './components/QuickFloatDock.vue'
import SiteNavbarMega from './components/SiteNavbarMega.vue'
import { useCatalogStore } from './stores/catalog'
import { useMemberStore } from './stores/member'
import { useTableStore } from './stores/table'
import './styles/site.css'

const route = useRoute()
const catalog = useCatalogStore()
const table = useTableStore()
const member = useMemberStore()

const showChrome = computed(() => !['/order', '/staff', '/kitchen'].includes(route.path))

onMounted(() => {
  void catalog.load()
  if (table.token) {
    void table.refresh()
    table.startStream()
  }
  if (member.token) {
    void member.loadProfile()
  }
})
</script>

<template>
  <SiteNavbarMega v-if="showChrome" />
  <RouterView />
  <GlobalCartDrawer v-if="showChrome" />
  <QuickFloatDock v-if="showChrome" />
  <footer v-if="showChrome" class="site-footer">
    <div class="site-footer-inner">
      <div class="footer-pledges">
        <div class="footer-pledge"><span>鲜</span>每日时令食材新鲜到店</div>
        <div class="footer-pledge"><span>溯</span>食材批次与过敏原公开可查</div>
        <div class="footer-pledge"><span>智</span>AI 桌边自由问答不被标签锁死</div>
        <div class="footer-pledge"><span>快</span>前厅复核后厨进度实时同步</div>
        <div class="footer-pledge"><span>礼</span>周二特惠与会员折扣自动立减</div>
      </div>
      <div class="footer-bottom">
        <span>© 一桌好菜 · 中餐厅智能点餐与供餐协同系统</span>
        <div class="footer-links">
          <RouterLink to="/">首页</RouterLink>
          <RouterLink to="/menu">完整菜单</RouterLink>
          <RouterLink to="/order">AI 桌边点餐</RouterLink>
          <RouterLink to="/login">会员服务</RouterLink>
          <RouterLink to="/staff">前厅工作台</RouterLink>
          <RouterLink to="/kitchen">后厨出菜看板</RouterLink>
        </div>
      </div>
    </div>
  </footer>
</template>
