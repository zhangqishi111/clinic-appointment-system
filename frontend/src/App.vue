<script setup>
import {onMounted,onUnmounted,computed} from 'vue'
import {useRouter,useRoute} from 'vue-router'
import zh from 'element-plus/es/locale/lang/zh-cn'
import {roles,useAuth,post,action,tick,get} from './core'
import {ElMessage} from 'element-plus'
const auth=useAuth(),route=useRoute(),router=useRouter()
const {run,busy}=action()
const role=computed(()=>auth.user?.role)
let timer
function logout(){
  run(async()=>{await post('/auth/logout');auth.user=null;router.replace('/login')})
}
async function check(){
  tick()
  if(!auth.user)return
  try{
    const me=await get('/auth/me')
    if(auth.user&&me.userId!==auth.user.userId){
      auth.user=me
      router.replace('/')
      ElMessage.warning('其他窗口已切换账号，已返回首页')
    }
  }catch(e){if(e.status!==401)ElMessage.error(e.message)}
}
onMounted(()=>{timer=setInterval(tick,2000);window.addEventListener('focus',check)})
onUnmounted(()=>{clearInterval(timer);window.removeEventListener('focus',check)})
</script>
<template>
<el-config-provider :locale="zh">
<template v-if="role&&route.path!=='/login'">
<header><div class="wrap bar">
<router-link class="brand" to="/"><img src="./logo.svg" alt="">青禾门诊</router-link>
<nav><router-link to="/">首页</router-link>
<router-link v-for="(label,i) in roles[role].slice(1)" :key="label" :to="'/'+role.toLowerCase()+'/'+(i+1)">{{label}}</router-link></nav>
<div class="account"><span class="avatar">{{auth.user.displayName[0]}}</span><span>{{auth.user.displayName}}<small>{{roles[role][0]}}端</small></span>
<button class="quiet" title="退出登录" aria-label="退出登录" :disabled="busy" @click="logout"><Icon name="SwitchButton"/></button></div>
</div></header>
<main class="wrap" :key="auth.user.userId">
<div class="title" v-if="route.meta.title"><div><small>青禾门诊　/　{{roles[role][0]}}端</small><h1>{{route.meta.title}}</h1></div></div>
<router-view :key="route.path"/>
</main>
<footer>青禾门诊 · 课程演示系统　|　仅使用模拟数据　·　北京时间</footer>
</template>
<router-view v-else-if="route.path==='/login'"/>
</el-config-provider>
</template>
