<script setup>
import {House,Calendar,Document,TrendCharts,SwitchButton,ArrowRight,Plus,Download,Refresh,User,Lock,Clock,FirstAidKit,Checked,Close,Edit,OfficeBuilding,DataAnalysis,Files,ArrowLeft,Warning,Ticket,Check,SuccessFilled} from '@element-plus/icons-vue'
const list={House,Calendar,Document,TrendCharts,SwitchButton,ArrowRight,Plus,Download,Refresh,User,Lock,Clock,FirstAidKit,Checked,Close,Edit,OfficeBuilding,DataAnalysis,Files,ArrowLeft,Warning,Ticket,Check,SuccessFilled}
defineProps({name:String})
</script>
<template><component :is="list[name]" class="icon" aria-hidden="true"/></template>
