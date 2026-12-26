<script setup>
import {ref,computed} from 'vue'
import {useRoute,onBeforeRouteLeave} from 'vue-router'
import {ElMessage} from 'element-plus'
import {useAuth,get,post,api,query,action,confirm,period,today,statuses,started,shift} from './core'
const doctor=useAuth().user.role==='DOCTOR'
const records=useRoute().meta.index===(doctor?2:3)
const day=ref(today()),status=ref(records?'COMPLETED':''),search=ref('')
const {data:rows,loading,error,load}=query(()=>doctor?
  (day.value?get('/doctor/appointments',{date:day.value,status:status.value}):[]):
  get('/appointments/me',{status:status.value}),[day,status])
const filtered=computed(()=>rows.value.filter(r=>[r.patientName,r.doctorName,r.departmentName,r.appointmentId,r.date].some(t=>t?.includes(search.value.trim()))))
const current=ref(null),draft=ref({}),original=ref(''),hasRecord=ref(false)
const {busy,run}=action()
const path=r=>'/appointments/'+r.appointmentId
async function open(r){
  const value=await get(path(r)+'/record')
  draft.value={chiefComplaint:value?.chiefComplaint||'',items:value?.examItems.join('\n')||'',followUpNotes:value?.followUpNotes||''}
  original.value=JSON.stringify(draft.value)
  hasRecord.value=!!value
  current.value=r
}
function change(r){
  const text=doctor?'完成后不可撤销，接下来可以填写就诊记录。':'取消后号源将释放，重新预约需再次查询余号。'
  run(async()=>{
    if(!await confirm(r.date+' '+period(r)+' · '+(r.patientName||r.doctorName)+'。'+text,doctor?'确认完成接诊':'确认取消预约',doctor?'确认完成':'确认取消'))return
    await post(path(r)+(doctor?'/complete':'/cancel'))
    ElMessage.success(doctor?'接诊已完成':'预约已取消')
    await load()
    if(doctor)await open(r)
  },load)
}
const discard=()=>!current.value||!doctor||original.value===JSON.stringify(draft.value)||confirm('尚有未保存的内容，确定放弃修改？','放弃编辑','放弃修改')
async function close(){if(!busy.value&&await discard())current.value=null}
onBeforeRouteLeave(to=>to.path==='/login'||discard())
function save(){
  const {chiefComplaint,items,followUpNotes}=draft.value
  if(!chiefComplaint.trim())return ElMessage.warning('请填写主诉')
  run(async()=>{
    await api(path(current.value)+'/record','put',{chiefComplaint:chiefComplaint.trim(),examItems:items.split(/[\n，,、]/).map(s=>s.trim()).filter(Boolean),followUpNotes:followUpNotes.trim()})
    current.value=null
    ElMessage.success('就诊记录已保存')
  })
}
</script>
<template>
<section class="panel">
<div class="filters">
<template v-if="doctor"><div class="datebox"><button aria-label="前一天" :disabled="!day" @click="day=shift(day,-1)"><Icon name="ArrowLeft"/></button><input aria-label="接诊日期" type="date" v-model="day"><button aria-label="后一天" :disabled="!day" @click="day=shift(day,1)"><Icon name="ArrowRight"/></button></div><button @click="day=today()">今天</button></template>
<select v-if="!records" v-model="status" aria-label="预约状态"><option value="">全部状态</option><option v-for="(label,k) in statuses" :key="k" :value="k">{{label}}</option></select>
<input v-model="search" type="search" aria-label="搜索" :placeholder="doctor?'搜索患者或预约号':'搜索科室、医生、日期或预约号'">
<button class="quiet" @click="load"><Icon name="Refresh"/> 刷新</button>
</div>
<div class="row"><h2>{{records?'已完成接诊':doctor?'患者列表':'预约列表'}} <em>{{filtered.length}}</em></h2><small>{{doctor?'按排班时间升序':'按就诊时间倒序'}}</small></div>
<State :loading="loading" :error="error" :empty="!filtered.length" :hint="doctor&&!day?'请选择接诊日期':records?'暂无符合条件的已完成接诊':'暂无符合条件的预约'" @retry="load">
<div class="table"><table><thead><tr><th>预约号</th><th>{{doctor?'患者':'科室 / 医生'}}</th><th>就诊日期</th><th>时段</th><th>状态</th><th>操作</th></tr></thead>
<tbody><tr v-for="r in filtered" :key="r.appointmentId"><td data-label="预约号">#{{r.appointmentId}}</td><td data-label="姓名/科室"><b>{{doctor?r.patientName:r.departmentName}}</b><small v-if="!doctor">{{r.doctorName}}</small></td><td data-label="就诊日期">{{r.date}}</td><td data-label="时段">{{period(r)}}</td><td data-label="状态"><span :class="['badge',r.status]">{{statuses[r.status]}}</span></td>
<td data-label="操作"><button class="link" v-if="r.status==='COMPLETED'" :disabled="busy" @click="run(()=>open(r))">{{doctor?'填写 / 修改':'查看记录'}}</button>
<template v-else-if="r.status==='BOOKED'">
<button class="link" v-if="doctor===started(r)" :disabled="busy" @click="change(r)">{{doctor?'完成接诊':'取消预约'}}</button>
<small v-else>{{doctor?'尚未开始':'已开始，不可取消'}}</small></template><span v-else>—</span></td></tr></tbody></table></div>
</State></section>
<el-dialog :model-value="!!current" :title="doctor?(hasRecord?'修改就诊记录':'填写就诊记录'):'就诊记录'" :before-close="close" :close-on-click-modal="false">
<template v-if="current">
<div class="summary"><b>{{current.patientName||current.doctorName}} · #{{current.appointmentId}}</b><small>{{current.date}}　{{period(current)}}</small></div>
<template v-if="doctor"><label>主诉（必填）<textarea v-model="draft.chiefComplaint" rows="3" placeholder="请填写模拟患者的主要症状"></textarea></label>
<label>检查项目<textarea v-model="draft.items" rows="2" placeholder="每行一项，也可以用逗号分隔"></textarea></label>
<label>随访备注<textarea v-model="draft.followUpNotes" rows="3" placeholder="填写随访安排或注意事项"></textarea></label></template>
<template v-else-if="hasRecord"><h3>主诉</h3><p class="pre">{{draft.chiefComplaint}}</p><h3>检查项目</h3><p class="pre">{{draft.items||'无'}}</p><h3>随访备注</h3><p class="pre">{{draft.followUpNotes||'无'}}</p></template>
<p v-else>医生尚未填写就诊记录，请稍后再查看。</p>
</template>
<template #footer><button @click="close">{{doctor?'取消':'关闭'}}</button><button v-if="doctor" class="primary" :disabled="busy" @click="save">保存记录</button></template>
</el-dialog>
</template>
