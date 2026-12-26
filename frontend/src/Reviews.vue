<script setup>
import {ref,computed} from 'vue'
import {ElMessage} from 'element-plus'
import {query,get,post,action} from './core'
const labels={PENDING:'待审核',APPROVED:'已通过',REJECTED:'已驳回'}
const status=ref('PENDING'),search=ref(''),selected=ref(null),reason=ref(''),errorText=ref('')
const {data,loading,error,load}=query(()=>get('/admin/doctor-applications',{status:status.value}),[status])
const rows=computed(()=>data.value.filter(r=>[r.username,r.displayName,r.departmentName,r.licenseNo].some(v=>v.includes(search.value.trim()))))
const {busy,run}=action()
function show(item){
  selected.value=item
  reason.value=''
  errorText.value=''
}
function review(decision){
  if(decision==='REJECTED'&&!reason.value.trim()){errorText.value='驳回时请填写原因';return}
  run(async()=>{
    await post('/admin/doctor-applications/'+selected.value.userId+'/review',
      decision==='APPROVED'?{status:decision}:{status:decision,reason:reason.value.trim()})
    selected.value=null
    ElMessage.success(decision==='APPROVED'?'审核通过，已加入科室医生列表':'申请已驳回')
    await load()
  },async e=>{if(e.code==='ALREADY_REVIEWED'){selected.value=null;await load()}})
}
</script>
<template>
<section class="panel">
  <div class="filters">
    <select aria-label="审核状态" v-model="status"><option value="">全部状态</option><option v-for="(label,key) in labels" :key="key" :value="key">{{label}}</option></select>
    <input type="search" v-model="search" placeholder="姓名、账号、科室或执业证号" aria-label="搜索申请">
    <button class="quiet" @click="load"><Icon name="Refresh"/>刷新</button>
  </div>
  <div class="row"><h2>医生注册申请 <em>{{rows.length}}</em></h2></div>
  <State :loading="loading" :error="error" :empty="!rows.length" hint="暂无符合条件的申请" @retry="load">
    <div class="table"><table>
      <thead><tr><th>姓名 / 账号</th><th>科室</th><th>职称</th><th>提交时间</th><th>状态</th><th>操作</th></tr></thead>
      <tbody><tr v-for="r in rows" :key="r.userId">
        <td data-label="姓名 / 账号"><b>{{r.displayName}}</b><small>{{r.username}}</small></td>
        <td data-label="科室">{{r.departmentName}}</td><td data-label="职称">{{r.title}}</td>
        <td data-label="提交时间">{{r.appliedAt.slice(0,16)}}</td>
        <td data-label="状态"><span class="badge" :class="{BOOKED:r.status==='PENDING',CANCELLED:r.status==='REJECTED'}">{{labels[r.status]}}</span></td>
        <td data-label="操作"><button class="link" @click="show(r)">{{r.status==='PENDING'?'审核':'查看详情'}}</button></td>
      </tr></tbody>
    </table></div>
  </State>
</section>
<el-dialog :model-value="!!selected" title="医生申请详情" :close-on-click-modal="false" :before-close="()=>{if(!busy)selected=null}">
  <article v-if="selected" class="pre">
    <div class="summary"><b>{{selected.displayName}} · {{selected.departmentName}}</b><small>{{selected.username}}　{{selected.title}}</small></div>
    <h3>执业证号</h3><p>{{selected.licenseNo}}</p>
    <template v-if="selected.status==='PENDING'">
      <label>驳回原因<textarea v-model="reason" maxlength="200" rows="3" placeholder="通过时无需填写，驳回原因对申请人可见"></textarea></label>
      <div role="alert" class="error">{{errorText}}</div>
    </template>
    <template v-else>
      <h3>{{labels[selected.status]}}</h3>
      <p>{{selected.reviewer}}　{{selected.reviewedAt.slice(0,16)}}</p>
      <p v-if="selected.reason">{{selected.reason}}</p>
    </template>
  </article>
  <template #footer>
    <button :disabled="busy" @click="selected=null">关闭</button>
    <template v-if="selected?.status==='PENDING'">
      <button class="danger" :disabled="busy" @click="review('REJECTED')">驳回</button>
      <button class="primary" :disabled="busy" @click="review('APPROVED')">审核通过</button>
    </template>
  </template>
</el-dialog>
</template>
