<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { useTableStore } from '../stores/table'

const table = useTableStore()
const showTop = ref(false)

function onScroll() {
  showTop.value = window.scrollY > 360
}

function scrollTop() {
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

onMounted(() => window.addEventListener('scroll', onScroll, { passive: true }))
onBeforeUnmount(() => window.removeEventListener('scroll', onScroll))
</script>

<template>
  <aside class="quick-float-dock" aria-label="快捷工具栏">
    <RouterLink to="/order" class="dock-btn" title="AI 桌边点餐">
      <span class="dock-icon">AI</span>
      <small>智能点餐</small>
    </RouterLink>
    <button type="button" class="dock-btn" title="本桌餐单" @click="table.openCart()">
      <span class="dock-icon">单</span>
      <small>本桌餐单</small>
      <b v-if="table.draftCount" class="dock-badge">{{ table.draftCount }}</b>
    </button>
    <RouterLink to="/menu" class="dock-btn" title="菜系筛选">
      <span class="dock-icon">菜</span>
      <small>八大菜系</small>
    </RouterLink>
    <RouterLink to="/login" class="dock-btn" title="会员中心">
      <span class="dock-icon">会</span>
      <small>会员中心</small>
    </RouterLink>
    <button v-if="showTop" type="button" class="dock-btn is-top" title="回到顶部" @click="scrollTop">
      <span class="dock-icon">↑</span>
      <small>回顶部</small>
    </button>
  </aside>
</template>
