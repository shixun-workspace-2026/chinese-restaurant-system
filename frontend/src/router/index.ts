import { createRouter, createWebHistory } from 'vue-router'
import HomeView from '../views/HomeView.vue'
import MenuView from '../views/MenuView.vue'
import LoginView from '../views/LoginView.vue'
import GuestView from '../views/guest/GuestView.vue'
import StaffView from '../views/staff/StaffView.vue'
import KitchenView from '../views/kitchen/KitchenView.vue'

export default createRouter({
  history: createWebHistory(),
  routes: [
    { path:'/', component:HomeView, meta:{ title:'一桌好菜 · 九大菜系' },
      beforeEnter:to=>to.query.table ? {path:'/order',query:to.query} : true },
    { path:'/menu', component:MenuView, meta:{ title:'菜单 · 一桌好菜' } },
    { path:'/order', component:GuestView, meta:{ title:'点餐助手 · 一桌好菜', workspace:true } },
    { path:'/login', component:LoginView, meta:{ title:'会员登录 · 一桌好菜' } },
    { path:'/staff', component:StaffView, meta:{ title:'前厅工作台 · 一桌好菜' } },
    { path:'/kitchen', component:KitchenView, meta:{ title:'后厨看板 · 一桌好菜' } },
    { path:'/:pathMatch(.*)*', redirect:'/' },
  ],
  scrollBehavior(_to,_from,saved){
    return saved || {top:0}
  },
})
