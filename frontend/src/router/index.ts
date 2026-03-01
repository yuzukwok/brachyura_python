import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/login',
      name: 'Login',
      component: () => import('@/views/Login.vue'),
    },
    {
      path: '/',
      component: () => import('@/layouts/MainLayout.vue'),
      redirect: '/dashboard',
      meta: { requiresAuth: true },
      children: [
        { path: 'dashboard', name: 'Dashboard', component: () => import('@/views/Dashboard.vue'), meta: { title: '仪表盘', icon: 'Odometer' } },
        { path: 'projects', name: 'Projects', component: () => import('@/views/Projects.vue'), meta: { title: '项目', icon: 'Folder' } },
        { path: 'spiders', name: 'Spiders', component: () => import('@/views/Spiders.vue'), meta: { title: '爬虫', icon: 'Cpu' } },
        { path: 'spiders/:id', name: 'SpiderDetail', component: () => import('@/views/SpiderDetail.vue'), meta: { title: '爬虫详情', hidden: true } },
        { path: 'ai-spider', name: 'AISpider', component: () => import('@/views/AISpider.vue'), meta: { title: 'AI 向导', icon: 'MagicStick' } },
        { path: 'tasks', name: 'Tasks', component: () => import('@/views/Tasks.vue'), meta: { title: '任务', icon: 'List' } },
        { path: 'tasks/:id', name: 'TaskDetail', component: () => import('@/views/TaskDetail.vue'), meta: { title: '任务详情', hidden: true } },
        { path: 'schedules', name: 'Schedules', component: () => import('@/views/Schedules.vue'), meta: { title: '定时任务', icon: 'Timer' } },
        { path: 'proxies', name: 'Proxies', component: () => import('@/views/Proxies.vue'), meta: { title: '代理池', icon: 'Connection' } },
        { path: 'accounts', name: 'Accounts', component: () => import('@/views/Accounts.vue'), meta: { title: '账号管理', icon: 'Key' } },
        { path: 'users', name: 'Users', component: () => import('@/views/Users.vue'), meta: { title: '用户', icon: 'User' } },
        { path: 'settings', name: 'Settings', component: () => import('@/views/SettingsView.vue'), meta: { title: '设置', icon: 'Setting' } },
      ],
    },
  ],
})

router.beforeEach((to) => {
  const token = localStorage.getItem('token')
  if (to.meta.requiresAuth && !token) {
    return { path: '/login' }
  }
})

export default router

export const menuRoutes = router.getRoutes().find(r => r.path === '/')?.children?.filter(c => !(c.meta as any)?.hidden) || []
