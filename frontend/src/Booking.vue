<script setup>
import {ref,computed,watch} from 'vue'
import {get,post,query,action,shift,today,weekday,period,confirm,started} from './core'
const dept=ref(''),day=ref(today()),success=ref(null)
const {data:depts,loading:pending,error:problem,load:retry}=query(()=>get('/departments'))
watch(depts,d=>{dept.value=d[0]?.departmentId||''})
const active=computed(()=>slots.value.filter(s=>!started({...s,date:day.value})))
const name=computed(()=>depts.value.find(d=>d.departmentId===dept.value)?.name)
const days=computed(()=>Array.from({length:7},(_,i)=>shift(today(),i)))
const {data:slots,loading,error,load}=query(()=>dept.value&&day.value?
  get('/schedules/available',{departmentId:dept.value,date:day.value}):[],[dept,day])
const {busy,run}=action()
function book(slot){
 const item={...slot,date:day.value,departmentName:name.value}
 run(async()=>{
  if(!await confirm([item.departmentName,item.doctorName,item.date,period(item)].join(' · '),'确认预约信息','确认预约'))return
  const result=await post('/appointments',{scheduleId:slot.scheduleId})
  success.value={...item,...result}
  await load()
 },load)
}
</script>
<template>
<section class="panel">
<State :loading="pending" :error="problem" :empty="!depts.length" hint="暂无可选科室" @retry="retry">
<div class="row"><h2>选择科室</h2></div>
<div class="chips"><button v-for="d in depts" :key="d.departmentId" :aria-pressed="dept===d.departmentId" @click="dept=d.departmentId">{{d.name}}</button></div>
<div class="row"><h2>就诊日期</h2><input aria-label="就诊日期" type="date" v-model="day" :min="today()"></div>
<div class="week"><button v-for="(d,i) in days" :key="d" :aria-pressed="day===d" @click="day=d">{{i===0?'今天':weekday(d)}}<b>{{d.slice(5).replace('-','/')}}</b></button></div>
</State></section>
<section class="panel"><div class="row"><h2>{{name}} · 可预约号源</h2><button class="link" @click="load"><Icon name="Refresh"/> 刷新</button></div>
<State :loading="loading" :error="error" :empty="!active.length" :hint="day?'当日暂无可预约号源，请更换日期或科室':'请先选择就诊日期'" @retry="load">
<div class="slot" v-for="r in active" :key="r.scheduleId">
<span class="tile"><Icon name="FirstAidKit"/></span><b>{{r.doctorName}}<small>{{name}}</small></b>
<span><Icon name="Clock"/> {{period(r)}}</span><b class="teal">余 {{r.remainingSlots}} 号</b>
<button class="primary" :disabled="busy" @click="book(r)">立即预约</button>
</div></State></section>
<el-dialog :model-value="!!success" title="预约成功" @close="success=null">
<template v-if="success"><div class="receipt"><Icon name="SuccessFilled"/> 预约号 #{{success.appointmentId}}</div>
<h3>{{success.departmentName}} · {{success.doctorName}}</h3><p>{{success.date}}　{{period(success)}}</p></template>
<template #footer><button @click="success=null">继续预约</button><router-link class="primary" to="/patient/2">查看我的预约</router-link></template>
</el-dialog>
</template>
