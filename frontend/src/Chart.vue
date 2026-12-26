<script setup>
import {onMounted,onBeforeUnmount,ref,watch} from 'vue'
import * as echarts from 'echarts/core'
import {BarChart,LineChart} from 'echarts/charts'
import {GridComponent,TooltipComponent,LegendComponent} from 'echarts/components'
import {CanvasRenderer} from 'echarts/renderers'
echarts.use([BarChart,LineChart,GridComponent,TooltipComponent,LegendComponent,CanvasRenderer])
const props=defineProps({rows:Array,weekly:Boolean})
const node=ref(null)
let chart,observer
function draw(){
 const week=props.weekly, trend=week&&props.rows.length>1
 const axis={type:'value',minInterval:1,splitLine:{lineStyle:{color:'#eaf0f4'}}}
 chart.setOption({
   color:['#118787','#ef9956'],textStyle:{color:'#617487'},
   grid:{left:42,right:week?20:52,bottom:40,top:58},
   tooltip:{trigger:'axis',renderMode:'richText'},legend:{top:0,right:0,icon:'circle',itemWidth:9},
   xAxis:{type:'category',data:props.rows.map(r=>week?r.key.slice(5):r.name),axisTick:{show:false},axisLine:{show:false}},
   yAxis:week?[axis]:[axis,{type:'value',min:0,max:100,axisLabel:{formatter:'{value}%'},splitLine:{show:false}}],
   series:[{name:'预约量',type:trend?'line':'bar',label:{show:props.rows.length<=6,position:'top',color:'#107672'},barMaxWidth:45,symbolSize:9,itemStyle:{borderRadius:[6,6,0,0]},areaStyle:trend?{color:'#c2e9e9',opacity:0.5}:undefined,data:props.rows.map(r=>r.total)},
   ...week?[]:[{name:'取消率',type:'bar',label:{show:props.rows.length<=5,position:'top',formatter:'{c}%',color:'#9b5723'},barMaxWidth:45,yAxisIndex:1,itemStyle:{borderRadius:[6,6,0,0]},tooltip:{valueFormatter:v=>v+'%'},data:props.rows.map(r=>Number((r.rate*100).toFixed(2)))}]]
 },true)
}
onMounted(()=>{chart=echarts.init(node.value);draw();observer=new ResizeObserver(()=>chart.resize());observer.observe(node.value)})
watch(()=>props.rows,()=>chart&&draw())
onBeforeUnmount(()=>{observer?.disconnect();chart?.dispose()})
</script>
<template><div ref="node" role="img" :aria-label="weekly?'每周预约量趋势':'各科室预约量与取消率'" style="height:260px"></div></template>
