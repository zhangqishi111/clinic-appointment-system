<script setup>
import {ref, reactive} from 'vue'
import {get,post,query} from './core'
import {ElMessage} from 'element-plus'
const emit=defineEmits(['registered','back'])
const doctor=ref(false), busy=ref(false), error=ref('')
const form=reactive({username:'',displayName:'',phone:'',password:'',repeat:'',departmentId:'',title:'',licenseNo:''})
const {data:departments,error:problem,loading,load}=query(
  ()=>doctor.value?get('/auth/departments'):[],[doctor])
async function submit(){
  if(busy.value)return
  error.value=''
  const {username,displayName,password,repeat,phone,title,licenseNo,departmentId}=form
  if(!/^[a-zA-Z0-9_]{3,32}$/.test(username.trim())){error.value='账号为 3 至 32 位字母、数字或下划线';return}
  if(!displayName.trim()){error.value='请填写姓名';return}
  if(!doctor.value&&!/^1[3-9][0-9]{9}$/.test(phone.trim())){error.value='请输入有效的 11 位手机号';return}
  if(doctor.value&&(!departmentId||!title.trim()||!licenseNo.trim())){error.value='请完整填写科室、职称和执业证号';return}
  if(password.length<8||!password.trim()){error.value='密码至少 8 位，不能全为空格';return}
  if(password!==repeat){error.value='两次输入的密码不一致';return}
  busy.value=true
  try{
    const profile=doctor.value?{role:'DOCTOR',departmentId,title,licenseNo}:{role:'PATIENT',phone}
    const result=await post('/auth/register',{username:username.trim(),displayName,password,...profile})
    ElMessage.success(doctor.value?'申请已提交，管理员审核通过后即可登录':'注册成功，请使用新账号登录')
    emit('registered',result.username)
  }catch(e){error.value=e.message}
  finally{busy.value=false}
}
</script>
<template>
<form class="signup" @submit.prevent="submit" @input="error=''" novalidate>
  <div class="row"><h1>注册账号</h1><button class="link" type="button" :disabled="busy" @click="emit('back')"><Icon name="ArrowLeft"/>返回登录</button></div>
  <div class="choices">
    <button type="button" :disabled="busy" :aria-pressed="!doctor" @click="doctor=false;error=''">患者注册</button>
    <button type="button" :disabled="busy" :aria-pressed="doctor" @click="doctor=true;error=''">医生申请</button>
  </div>
  <label>账号<input v-model="form.username" autocomplete="username" maxlength="32" placeholder="3 至 32 位字母、数字或下划线"></label>
  <label>姓名<input v-model="form.displayName" maxlength="100" placeholder="请输入姓名"></label>
  <template v-if="doctor">
    <div class="pair">
      <label>科室<select v-model="form.departmentId" :disabled="loading"><option value="">请选择科室</option><option v-for="d in departments" :key="d.departmentId" :value="d.departmentId">{{d.name}}</option></select></label>
      <label>职称<input v-model="form.title" maxlength="64" placeholder="如主治医师"></label>
    </div>
    <button type="button" class="link" v-if="problem" @click="load">科室加载失败，点击重试</button>
    <label>执业证号<input v-model="form.licenseNo" maxlength="64" placeholder="请输入执业证号"></label>
  </template>
  <label v-else>手机号<input v-model="form.phone" type="tel" inputmode="numeric" maxlength="11" placeholder="11 位手机号"></label>
  <label>密码<input v-model="form.password" type="password" maxlength="128" autocomplete="new-password" placeholder="至少 8 位"></label>
  <label>确认密码<input v-model="form.repeat" type="password" maxlength="128" autocomplete="new-password" placeholder="请再次输入密码"></label>
  <div class="error" role="alert">{{error}}</div>
  <el-button type="primary" :loading="busy" native-type="submit">{{doctor?'提交审核':'完成注册'}}</el-button>
</form>
</template>
<style scoped>
.signup .choices{margin:12px 0 18px}
.signup label{margin-top:11px}
.signup input,.signup select{height:43px;font-weight:400}
.signup input::placeholder{color:#8293a1}
</style>
