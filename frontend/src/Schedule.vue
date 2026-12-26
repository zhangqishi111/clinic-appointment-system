<script setup>
import {ref,watch} from 'vue'
import {ElMessage} from 'element-plus'
import {get,api,query,action,confirm,period,today,started} from './core'
const dept=ref(''),doctor=ref(''),day=ref(''),enabled=ref('')
const {data:depts,error:deptError,load:reload}=query(()=>get('/departments'))
const doctors=id=>id?get('/doctors',{departmentId:id}):[]
watch(dept,()=>doctor.value='')
const {data:staff,error:staffError,load:retry}=query(()=>doctors(dept.value),[dept])
const {data:rows,loading,error,load}=query(()=>get('/admin/schedules',{departmentId:dept.value,doctorId:doctor.value,date:day.value,enabled:enabled.value}),[dept,doctor,day,enabled])
const {busy,run}=action()
const form=ref(null),unit=ref(''),warning=ref('')
const {data:options,error:optionError,load:again}=query(()=>doctors(unit.value),[unit])
function reset(){dept.value=doctor.value=day.value=enabled.value=''}
function show(r){
  warning.value=''
  unit.value=r?.departmentId||dept.value||depts.value[0]?.departmentId||''
  form.value=r?{...r}:{doctorId:doctor.value,date:day.value||today(),startTime:'',endTime:'',totalSlots:10}
}
function save(){
  const {scheduleId,doctorId,date,startTime,endTime,totalSlots}=form.value
  if(!Number.isInteger(totalSlots)||totalSlots<1||totalSlots>4294967295){warning.value='总号源必须为有效正整数';return}
  if(!scheduleId){
    if(!doctorId||!date||!startTime||!endTime){warning.value='请填写全部排班信息';return}
    if(startTime>=endTime){warning.value='结束时间须晚于开始时间';return}
    if(started(form.value)){warning.value='请选择未来的排班时段';return}
  }else if(totalSlots<form.value.occupied){warning.value='总号源不能少于已占用号源';return}
  run(async()=>{
    if(scheduleId)await api('/admin/schedules/'+scheduleId,'patch',{totalSlots})
    else{
      await api('/admin/schedules','post',{doctorId,date,startTime,endTime,totalSlots})
      reset()
      day.value=date
    }
    form.value=null
    ElMessage.success(scheduleId?'号源已更新':'排班已新增')
    await load()
  },e=>{warning.value=e.message})
}
function toggle(r){
  const label=r.enabled?'停用':'启用'
  run(async()=>{
    if(!await confirm(r.doctorName+' · '+r.date+' '+period(r)+(r.enabled?'。停用后不再接受新预约，已有预约保留。':'。启用时系统将检查排班冲突。'),label+'排班','确认'+label))return
    await api('/admin/schedules/'+r.scheduleId,'patch',{enabled:!r.enabled})
    ElMessage.success('排班已'+label)
    await load()
  },load)
}
</script>
<template>
<section class="panel">
<div class="filters">
<select aria-label="科室筛选" v-model="dept"><option value="">全部科室</option><option v-for="d in depts" :key="d.departmentId" :value="d.departmentId">{{d.name}}</option></select>
<select aria-label="医生筛选" v-model="doctor" :disabled="!dept"><option value="">{{dept?'全部医生':'请先选择科室'}}</option><option v-for="r in staff" :key="r.doctorId" :value="r.doctorId">{{r.doctorName}}</option></select>
<input type="date" aria-label="排班日期筛选" v-model="day">
<select aria-label="启用状态" v-model="enabled"><option value="">全部状态</option><option value="true">已启用</option><option value="false">已停用</option></select>
<button @click="reset">重置</button><button class="quiet" @click="load"><Icon name="Refresh"/>刷新</button>
</div>
<button v-if="deptError||staffError" @click="reload();retry()">加载失败，重新获取科室和医生</button>
<div class="row"><h2>排班列表 <em>{{rows.length}}</em></h2><button class="primary" @click="show()" :disabled="busy||!depts.length"><Icon name="Plus"/>新增排班</button></div>
<State :loading="loading" :error="error" :empty="!rows.length" hint="暂无符合条件的排班" @retry="load">
<div class="table"><table><thead><tr><th>科室 / 医生</th><th>日期</th><th>出诊时段</th><th>余号 / 总号源</th><th>状态</th><th>操作</th></tr></thead><tbody>
<tr v-for="r in rows" :key="r.scheduleId">
<td data-label="科室/医生"><b>{{r.departmentName}}</b><small>{{r.doctorName}}</small></td><td data-label="日期">{{r.date}}</td><td data-label="出诊时段">{{period(r)}}</td>
<td data-label="余号/总号源">{{r.remainingSlots}} / {{r.totalSlots}}<div class="meter"><i :style="{width:r.remainingSlots/r.totalSlots*100+'%'}"></i></div></td>
<td data-label="状态"><span class="badge" :class="{CANCELLED:!r.enabled}">{{r.enabled?'已启用':'已停用'}}</span><small v-if="started(r)">已开始</small></td>
<td data-label="操作"><button class="link" :disabled="busy" @click="show({...r,occupied:r.totalSlots-r.remainingSlots})">调整号源</button><button class="link" :class="{danger:r.enabled}" :disabled="busy" @click="toggle(r)">{{r.enabled?'停用':'启用'}}</button></td>
</tr></tbody></table></div></State>
</section>
<el-dialog :model-value="!!form" :title="form?.scheduleId?'调整号源':'新增排班'" :close-on-click-modal="false" :before-close="()=>{if(!busy)form=null}">
<form v-if="form" @submit.prevent="save" id="schedule">
<div v-if="form.scheduleId" class="summary">{{form.doctorName}} · {{form.date}} {{period(form)}}<small>已占用 {{form.occupied}} 个号源</small></div>
<template v-else>
<div class="pair"><label>科室<select v-model="unit" @change="form.doctorId=''"><option v-for="d in depts" :key="d.departmentId" :value="d.departmentId">{{d.name}}</option></select></label>
<label>医生<select v-model="form.doctorId"><option value="">请选择医生</option><option v-for="r in options" :key="r.doctorId" :value="r.doctorId">{{r.doctorName}}</option></select></label></div>
<button v-if="optionError" type="button" @click="again">重新加载医生</button>
<label>出诊日期<input type="date" v-model="form.date" :min="today()"></label>
<div class="pair"><label>开始时间<input type="time" v-model="form.startTime"></label><label>结束时间<input type="time" v-model="form.endTime"></label></div>
</template>
<label>总号源<input type="number" step="1" min="1" v-model.number="form.totalSlots"></label>
<div role="alert" class="error">{{warning}}</div></form>
<template #footer><button :disabled="busy" @click="form=null">取消</button><button class="primary" form="schedule" type="submit" :disabled="busy">保存排班</button></template>
</el-dialog>
</template>
