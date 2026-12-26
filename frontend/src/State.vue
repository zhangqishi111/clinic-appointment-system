<script setup>
defineProps({loading:Boolean,error:String,empty:Boolean,hint:String})
defineEmits(['retry'])
</script>
<template>
<div v-if="loading||error||empty" class="empty" role="status" v-loading="loading">
  <template v-if="!loading"><Icon :name="error?'Warning':'Files'"/><p>{{error||hint||'暂无符合条件的数据'}}</p>
  <button v-if="error" class="link" @click="$emit('retry')">重新加载</button><slot v-else name="empty"/></template>
</div>
<slot v-else/>
</template>
