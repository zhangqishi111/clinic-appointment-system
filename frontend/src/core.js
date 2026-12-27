import axios from 'axios'
import {defineStore} from 'pinia'
import {ref, onUnmounted, watch} from 'vue'
import {ElMessage, ElMessageBox} from 'element-plus'

export const roles = {
  PATIENT:['患者','门诊预约','我的预约','就诊记录'],
  DOCTOR:['医生','接诊清单','病历管理'],
  ADMIN:['管理员','排班管理','预约统计','医生审核']
}
export const statuses={BOOKED:'待接诊',COMPLETED:'已完成',CANCELLED:'已取消'}
export const useAuth=defineStore('auth',()=>({user:ref(null)}))
export const http=axios.create({baseURL:'/api',timeout:12000})
export async function api(url,method='get',body={}){
  const params=Object.fromEntries(Object.entries(body).filter(([,v])=>v!==''&&v!=null))
  try{
    const r=await http({url,method,...(method==='get'?{params}:{data:body})})
    return r.data?.data
  }catch(e){
    const res=e.response
    const err=new Error(res?.data?.message || (res?'服务暂不可用，请稍后重试':'网络连接失败，请检查后端服务'))
    err.code=res?.data?.code
    err.status=res?.status
    throw err
  }
}
export const get=(url,p)=>api(url,'get',p)
export const post=(url,p)=>api(url,'post',p)
export const clock=ref('')
export function tick(){
  clock.value=new Date(Date.now()+28800000).toISOString().slice(0,16).replace('T',' ')
}
tick()
export const today=()=>clock.value.slice(0,10)
export const shift=(day,n)=>new Date(Date.parse(day)+n*86400000).toISOString().slice(0,10)
export const weekday=day=>'周'+'日一二三四五六'[new Date(day).getUTCDay()]
export const started=r=>r.date+' '+r.startTime<=clock.value
export const period=r=>r.startTime+' – '+r.endTime
export const pct=x=>Number((x*100).toFixed(2))+'%'
export function confirm(text,title,button){
  return ElMessageBox.confirm(text,title,{confirmButtonText:button,cancelButtonText:'返回',type:'warning',closeOnClickModal:false}).then(()=>true,()=>false)
}
// 丢弃快速切换筛选条件后才返回的旧请求。
export function query(fetcher,sources=[],initial=[]){
  const data=ref(initial),loading=ref(false),error=ref('')
  let seq=0
  async function load(){
    const id=++seq
    error.value=''
    loading.value=true
    data.value=initial
    try{
      const value=await fetcher()
      if(id===seq)data.value=value
    }catch(e){if(id===seq)error.value=e.message}
    finally{if(id===seq)loading.value=false}
  }
  watch(sources,load,{immediate:true})
  onUnmounted(()=>seq++)
  return {data,loading,error,load}
}
export function action(){
  const busy=ref(false)
  async function run(fn,fail){
    if(busy.value)return
    busy.value=true
    try{await fn()}catch(e){
      ElMessage.error(e.message)
      if(fail)await fail(e)
    }finally{busy.value=false}
  }
  return {busy,run}
}
