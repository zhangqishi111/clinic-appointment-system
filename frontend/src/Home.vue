<script setup>
import {computed} from 'vue'
import {useAuth,roles,query,get,today,weekday,period,started,statuses,clock} from './core'
const user=useAuth().user, role=user.role
const patient=role==='PATIENT',doctor=role==='DOCTOR',admin=role==='ADMIN'
const day=computed(()=>clock.value.slice(0,10))
const links={
  PATIENT:[['Calendar','按科室和日期查找号源'],['Ticket','查看详情或取消预约'],['Document','查阅检查项目和随访备注']],
  DOCTOR:[['FirstAidKit','查看患者，完成接诊'],['Document','新建或修改就诊记录']],
  ADMIN:[['Calendar','新增排班、调整号源和启停状态'],['TrendCharts','按周和科室查看预约量与取消率'],['Checked','审核医生资料与执业信息']]
}
const path='/'+role.toLowerCase()+'/'
const {data:rows,loading,error,load}=query(()=>patient?get('/appointments/me'):get(doctor?'/doctor/appointments':'/admin/schedules',{date:day.value}),[day])
const summary=computed(()=>admin?[
 ['今日排班',rows.value.length],['启用排班',rows.value.filter(r=>r.enabled).length],
 ['可约号源',rows.value.reduce((v,r)=>v+(r.enabled&&!started(r)?r.remainingSlots:0),0)]
]:Object.entries(statuses).map(([k,v])=>[v,rows.value.filter(r=>r.status===k).length]))
const list=computed(()=>patient?[...rows.value].sort((a,b)=>{
 const priority=r=>r.status==='BOOKED'&&!started(r)?0:1
 return priority(a)-priority(b)||(!priority(a)?(a.date+a.startTime).localeCompare(b.date+b.startTime):0)
}).slice(0,5):rows.value.slice(0,5))
</script>
<template>
<section class="hero"><div><div class="kicker">{{today().replaceAll('-',' / ')}}　{{weekday(today())}}</div>
<h1>你好，{{user.displayName}}</h1>
<p>{{patient?'查看预约安排，及时了解就诊记录。':doctor?'查看今日接诊安排，及时补充就诊记录。':'查看今日排班与号源，掌握门诊预约情况。'}}</p></div><img src="./clinic.svg" alt=""></section>
<div class="shortcuts" :class="{three:!doctor}">
<router-link v-for="([icon,desc],i) in links[role]" :key="icon" :to="path+(i+1)" class="panel shortcut">
<span class="tile"><Icon :name="icon"/></span><span><b>{{roles[role][i+1]}}</b><small>{{desc}}</small></span><Icon name="ArrowRight"/></router-link>
</div>
<section class="panel">
<div class="row"><h2>{{patient?'我的预约概览':doctor?'今日接诊':'今日排班'}}</h2><router-link class="link" :to="path+(patient?2:1)">查看全部 <Icon name="ArrowRight"/></router-link></div>
<State :loading="loading" :error="error" @retry="load">
<div class="metrics soft"><div v-for="[label,n] in summary" :key="label"><small>{{label}}</small><strong>{{n}}</strong></div></div>
<div class="brief" v-for="r in list" :key="r.appointmentId||r.scheduleId"><b>{{patient?r.date:''}} {{period(r)}}</b><span>{{doctor?r.patientName:r.departmentName+' · '+r.doctorName}}</span><span v-if="admin">余 {{r.remainingSlots}} / {{r.totalSlots}}</span><span class="badge" :class="r.status||(!r.enabled?'CANCELLED':'')">{{admin?(r.enabled?'已启用':'已停用'):statuses[r.status]}}</span></div>
<p class="muted" v-if="!rows.length">{{patient?'还没有预约，点击门诊预约查询号源。':'今天暂无安排，可在列表中查询其他日期。'}}</p>
</State>
</section>
</template>
