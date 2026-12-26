<script setup>
import {ref,computed,defineAsyncComponent} from 'vue'
import {get,query,shift,today,pct} from './core'
import {aggregate,csv} from './summary'
const Chart=defineAsyncComponent(()=>import('./Chart.vue'))
const start=ref(shift(today(),-27)),end=ref(today()),dept=ref('')
const {data:depts,error:problem,load:retry}=query(()=>get('/departments'))
const {data:rows,error,loading,load}=query(()=>{
 if(!start.value||!end.value||start.value>end.value||end.value>'9999-12-30')throw Error('请选择有效的起止日期，结束日期不能早于开始日期')
 return get('/admin/appointment-stats',{departmentId:dept.value,startDate:start.value,endDate:shift(end.value,1)})
},[start,end,dept])
const byDept=computed(()=>aggregate(rows.value,'departmentId'))
const byWeek=computed(()=>aggregate(rows.value,'weekStart').sort((a,b)=>a.key.localeCompare(b.key)))
const total=computed(()=>aggregate(rows.value,'all')[0]||{total:0,cancelled:0,rate:0})
const cols=['周起始日','科室','预约量','取消量','取消率']
function download(){
 const data=csv([cols,...rows.value.map(r=>[r.weekStart,r.departmentName,r.totalCount,r.cancelledCount,pct(r.cancelRate)])])
 const a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([data],{type:'text/csv;charset=utf-8'}))
 a.download='预约统计_'+start.value+'_'+end.value+'.csv'
 a.click()
 setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
</script>
<template>
<section class="panel">
<div class="filters">
<input aria-label="开始日期" type="date" v-model="start"> 至 <input aria-label="结束日期" type="date" v-model="end">
<select aria-label="统计科室" v-model="dept"><option value="">全部科室</option><option v-for="d in depts" :key="d.departmentId" :value="d.departmentId">{{d.name}}</option></select>
<button @click="start=shift(today(),-6);end=today()">近 7 天</button><button class="quiet" @click="load"><Icon name="Refresh"/>刷新</button>
<button class="primary push" :disabled="!rows.length" @click="download"><Icon name="Download"/>导出 CSV</button>
</div>
<button v-if="problem" @click="retry">重新加载科室</button>
<small>按就诊日期统计，包含首尾两天。预约量含已取消预约，取消率为取消量除以预约量。</small>
</section>
<State :loading="loading" :error="error" :empty="!rows.length" hint="该区间暂无预约，试试扩大日期范围" @retry="load">
<div class="metrics panel"><div><small>预约总量</small><strong>{{total.total}}</strong></div><div><small>取消总量</small><strong>{{total.cancelled}}</strong></div><div><small>总体取消率</small><strong>{{pct(total.rate)}}</strong></div></div>
<div class="pair graphs"><section class="panel"><h2>科室对比</h2><Chart :rows="byDept"/></section><section class="panel"><h2>每周预约量</h2><Chart weekly :rows="byWeek"/><small>横轴为周一，仅展示有预约的周。</small></section></div>
<section class="panel"><h2>统计明细</h2><div class="table"><table><thead><tr><th v-for="col in cols" :key="col">{{col}}</th></tr></thead><tbody><tr v-for="r in rows" :key="r.weekStart+r.departmentId"><td data-label="周起始日">{{r.weekStart}}</td><td data-label="科室">{{r.departmentName}}</td><td data-label="预约量">{{r.totalCount}}</td><td data-label="取消量">{{r.cancelledCount}}</td><td data-label="取消率">{{pct(r.cancelRate)}}</td></tr></tbody></table></div></section>
</State>
</template>
