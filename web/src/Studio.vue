<script setup>
import './studio.css'
import GameView from './GameView.vue'
defineProps({s:Object,layout:String})
const preview = new URLSearchParams(location.search).get('preview') === '1'
</script>
<template>
  <main v-if="layout==='mix' && s.phase==='game_intro'" class="stage game-opening">
    <GameView :s="s" video/>
  </main>
  <div v-else-if="layout==='mix'" class="mix-viewport">
    <main class="mix" :class="{'no-motion':!s.motion, 'mix-preview':preview}">
      <div class="mix-backdrop" aria-hidden="true"></div>
      <img class="mix-logo" src="/brand/logo.webp" alt="PRODяк">
      <div class="mix-emblem" aria-hidden="true">
        <div :key="s.round+'-'+(s.active || 'board')+'-'+s.phase" class="foil-star">
          <i v-for="layer in 5" :key="layer" :style="{'--layer':layer}"></i>
        </div>
      </div>
      <section v-for="(n,i) in ['Ксюша',...s.names]" :key="i" class="cam"
        :class="['cam-'+i, {hot:i>0 && s.speaker===i-1 && ['speaking','judged'].includes(s.phase)}]"
        :aria-label="n">
        <span v-if="i" class="camera-score" :key="s.scores[i-1]" :aria-label="s.scores[i-1]+' очков'">{{s.scores[i-1]}}</span>
        <div class="nameplate">
          <small>{{i ? 'Игрок 0'+i : 'Ведущая'}}</small><strong>{{n}}</strong>
        </div>
      </section>
      <div class="mixgame"><GameView :s="s" video broadcast/></div>
    </main>
  </div>
  <div v-else class="singlecam" :class="{wide:layout==='wide'}"><img src="/brand/logo.webp" alt="PRODяк"><div class="lower">
    <small>{{layout==='host'?'Ведущая':layout==='wide'?'Своя игра':'Председатель'}}</small>
    <strong>{{layout==='host'?'Ксюша':layout==='wide'?'PRODяк':s.names[Number(layout)-1]}}</strong>
    <b v-if="['1','2','3'].includes(layout)">{{s.scores[Number(layout)-1]}} очков</b>
  </div></div>
</template>
