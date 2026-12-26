<script setup>
import {ref} from 'vue'
import {useRouter} from 'vue-router'
import {useAuth,post} from './core'
const accounts=[['患者','patient_demo'],['王患者','patient_demo_3'],['医生','doctor_demo'],['管理员','admin_demo']]
const name=ref('patient_demo'),password=ref(''),error=ref(''),busy=ref(false)
const auth=useAuth(),router=useRouter()
async function login(){
  if(busy.value)return
  if(!name.value.trim()||!password.value){error.value='请输入账号和密码';return}
  busy.value=true
  try{
    auth.user=await post('/auth/login',{username:name.value.trim(),password:password.value})
    await router.replace('/')
  }catch(e){error.value=e.message}
  finally{busy.value=false}
}
</script>
<template>
<div class="login">
<section class="art"><div class="brand"><img src="./logo.svg" alt="">青禾门诊</div>
<div class="intro"><span class="kicker">QINGHE　/　OUTPATIENT CARE</span>
<h1>门诊预约与就诊记录</h1><p>预约挂号、医生接诊与排班管理</p></div>
<img class="scene" src="./clinic.svg" alt=""></section>
<section class="entry"><form @submit.prevent="login">
<div class="brand mobile"><img src="./logo.svg" alt="">青禾门诊</div>
<h1>欢迎登录</h1><p>选择演示账号，或直接输入账号登录</p>
<div class="choices"><button type="button" v-for="[label,id] in accounts" :key="id" :aria-pressed="name===id" @click="name=id;error=''">{{label}}</button></div>
<label>账号<el-input v-model="name" autocomplete="username" placeholder="请输入账号" @input="error=''"><template #prefix><Icon name="User"/></template></el-input></label>
<label>密码<el-input v-model="password" type="password" show-password autocomplete="current-password" placeholder="请输入演示密码" @input="error=''"><template #prefix><Icon name="Lock"/></template></el-input></label>
<div class="error" role="alert">{{error}}</div>
<el-button type="primary" :loading="busy" native-type="submit">登录系统 <Icon name="ArrowRight"/></el-button>
<small>演示密码可在后端启动窗口查看</small>
</form><footer>课程演示环境 · 请勿录入真实患者信息</footer></section>
</div>
</template>
