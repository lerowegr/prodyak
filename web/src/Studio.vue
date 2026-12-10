<script setup>
import GameView from './GameView.vue'
defineProps({s:Object,layout:String})
</script>
<template>
  <div v-if="layout==='mix'" class="mix">
    <div class="cams"><div v-for="(n,i) in ['Ксюша',...s.names]" class="cam" :class="{hot:s.speaker!==null && i===s.speaker+1}">
      <span>{{n}}</span><b v-if="i">{{s.scores[i-1]}}</b></div></div>
    <div class="mixgame"><GameView :s="s" video/></div>
  </div>
  <div v-else class="singlecam" :class="{wide:layout==='wide'}"><img src="/brand/logo.webp" alt="PRODяк"><div class="lower">
    <small>{{layout==='host'?'Ведущая':layout==='wide'?'Своя игра':'Председатель'}}</small>
    <strong>{{layout==='host'?'Ксюша':layout==='wide'?'PRODяк':s.names[Number(layout)-1]}}</strong>
    <b v-if="['1','2','3'].includes(layout)">{{s.scores[Number(layout)-1]}} очков</b>
  </div></div>
</template>
