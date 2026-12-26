<script setup>
import {ref} from 'vue'
import Register from './Register.vue'
const registering=ref(false)
function registered(username){name.value=username;password.value='';error.value='';registering.value=false}
import {useRouter} from 'vue-router'
import {useAuth,post} from './core'
const accounts=[['患者','patient_demo'],['医生','doctor_demo'],['管理员','admin_demo']]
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
<section class="entry" :class="{registering}">
<Register v-if="registering" @back="registering=false" @registered="registered"/>
<form v-else @submit.prevent="login">
<div class="brand mobile"><img src="./logo.svg" alt="">青禾门诊</div>
<h1>欢迎登录</h1>
<div class="choices"><button type="button" v-for="[label,id] in accounts" :key="id" :aria-pressed="name===id" @click="name=id;error=''">{{label}}</button></div>
<label>账号<el-input v-model="name" autocomplete="username" placeholder="请输入账号" @input="error=''"><template #prefix><Icon name="User"/></template></el-input></label>
<label>密码<el-input v-model="password" type="password" show-password autocomplete="current-password" placeholder="请输入密码" @input="error=''"><template #prefix><Icon name="Lock"/></template></el-input></label>
<div class="error" role="alert">{{error}}</div>
<el-button type="primary" :loading="busy" native-type="submit">登录系统 <Icon name="ArrowRight"/></el-button>
<div class="switch-form">还没有账号？<button type="button" class="link" @click="registering=true;error='';password=''">注册账号</button></div>
</form></section>
</div>
</template>
