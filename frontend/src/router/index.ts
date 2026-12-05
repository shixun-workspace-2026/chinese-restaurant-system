import { createRouter, createWebHistory } from 'vue-router'
import HomeView from '../views/HomeView.vue'

export default createRouter({
  history: createWebHistory(),
  routes: [
    { path:'/', component:HomeView, meta:{ title:'一桌好菜 · 九大菜系' },
      beforeEnter:to=>to.query.table ? {path:'/order',query:to.query} : true },
    { path:'/menu', component:()=>import('../views/MenuView.vue'), meta:{ title:'菜单 · 一桌好菜' } },
    { path:'/dish/:id', component:()=>import('../views/DishDetailView.vue'), meta:{ title:'菜品详情 · 一桌好菜' } },
    { path:'/order', component:()=>import('../views/guest/GuestView.vue'), meta:{ title:'点餐助手 · 一桌好菜', workspace:true } },
    { path:'/login', component:()=>import('../views/LoginView.vue'), meta:{ title:'会员登录 · 一桌好菜' } },
    { path:'/staff', component:()=>import('../views/staff/StaffView.vue'), meta:{ title:'前厅工作台 · 一桌好菜', workspace:true } },
    { path:'/kitchen', component:()=>import('../views/kitchen/KitchenView.vue'), meta:{ title:'后厨看板 · 一桌好菜', workspace:true } },
    { path:'/:pathMatch(.*)*', redirect:'/' },
  ],
  scrollBehavior(_to,_from,saved){
    return saved || {top:0}
  },
})
