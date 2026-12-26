import {createApp} from 'vue'
import {createPinia} from 'pinia'
import {createRouter,createWebHistory} from 'vue-router'
import {ElMessage,ElMessageBox,ElDialog,ElInput,ElButton,ElLoading,ElConfigProvider} from 'element-plus'
import 'element-plus/dist/index.css'
import './style.css'
import {http,get,useAuth,roles} from './core'
import App from './App.vue'
import Login from './Login.vue'
import Home from './Home.vue'
import Booking from './Booking.vue'
import Visits from './Visits.vue'
import Schedule from './Schedule.vue'
import Stats from './Stats.vue'
import Reviews from './Reviews.vue'
import Icon from './Icon.vue'
import State from './State.vue'

const views={PATIENT:[Booking,Visits,Visits],DOCTOR:[Visits,Visits],ADMIN:[Schedule,Stats,Reviews]}
const routes=[{path:'/login',component:Login},{path:'/',component:Home}]
for(const [role,pages] of Object.entries(views)){
  pages.forEach((component,i)=>routes.push({path:'/'+role.toLowerCase()+'/'+(i+1),component,meta:{role,title:roles[role][i+1],index:i+1}}))
}
routes.push({path:'/:pathMatch(.*)*',redirect:'/'})
const router=createRouter({history:createWebHistory(),routes,scrollBehavior:()=>({top:0})})
const app=createApp(App).use(createPinia())
const auth=useAuth()
let checked=false
router.beforeEach(async to=>{
  if(!checked){
    try{auth.user=await get('/auth/me')}catch(e){if(e.status!==401)ElMessage.error(e.message)}
    checked=true
  }
  if(!auth.user)return to.path==='/login'||'/login'
  if(to.path==='/login'||(to.meta.role&&to.meta.role!==auth.user.role))return '/'
  document.title=(to.meta.title||'工作台')+' · 青禾门诊'
})
http.interceptors.response.use(undefined,e=>{
  if(e.response?.status===401&&auth.user&&e.config.url!=='/auth/login'){
    auth.user=null
    ElMessageBox.close()
    router.replace('/login')
    ElMessage.warning('登录已过期，请重新登录')
  }
  return Promise.reject(e)
})
for(const el of [ElDialog,ElInput,ElButton,ElConfigProvider])app.component(el.name,el)
app.use(ElLoading).component('Icon',Icon).component('State',State).use(router).mount('#app')
