<script setup>
import {computed,ref,onMounted,onBeforeUnmount} from 'vue'
import {useSession} from './session.js'
import Host from './Host.vue'
import GameView from './GameView.vue'
import Studio from './Studio.vue'
const path=location.pathname.replace(/\/$/,'') || '/', home=path==='/', host=path==='/host'
const player=path.startsWith('/player/'),studio=path.startsWith('/studio/')
const {state:s,error,online,busy,locked,login,act}=useSession(path)
const key=ref(''),seat=Number(path.split('/')[2])-1
const active=computed(()=>s.value?.questions.find(q=>q.id===s.value.active))
const allowed=computed(()=>player && online.value && s.value?.phase==='open' && !s.value.attempted.includes(seat) && (!active.value?.eligible || active.value.eligible.includes(seat)))
const caption=computed(()=>allowed.value?'Ответить':s.value?.phase==='speaking' && s.value.speaker===seat?'Вы отвечаете':'Кнопка закрыта')
function buzz(){if(allowed.value && !busy.value)act('buzz')}
function press(e){if(player && e.code==='Space' && !locked.value && !e.repeat && !['INPUT','TEXTAREA'].includes(e.target.tagName)){e.preventDefault();buzz()}}
onMounted(()=>{window.addEventListener('keydown',press);if(studio)document.body.classList.add('transparent')})
onBeforeUnmount(()=>window.removeEventListener('keydown',press))
</script>
<template>
<main v-if="home" class="landing">
  <header class="mast"><div class="identity"><img src="/brand/logo.webp" alt="PRODяк"><b>Игровая студия</b></div><a href="/screen">Экран зала <span>↗</span></a></header>
  <section class="cover">
    <div class="poster"><div class="poster-art" aria-hidden="true"><img class="poster-star" src="/brand/star.webp" alt=""><img class="poster-mic" src="/brand/mic.webp" alt=""></div>
      <img class="poster-logo" src="/brand/logo.webp" alt="PRODяк"><div class="poster-label">Своя игра</div></div>
    <div class="entrance"><p class="eyebrow">Три председателя × одна ведущая</p><h1>Игровая<br><em>студия</em></h1>
      <div class="entrylinks"><a class="entry" href="/host"><span><small>Управление игрой</small><strong>Пульт ведущей</strong></span><i>↗</i></a>
      <a class="entry" href="/screen"><span><small>Показ и запись</small><strong>Экран зала</strong></span><i>↗</i></a></div>
      <p class="muted">Участники входят по личным ссылкам из пульта ведущей.</p>
    </div>
  </section>
  <details class="production"><summary>Кадры для записи <span>＋</span></summary><div class="framegrid"><a v-for="(label,i) in ['Композиция 4 + игра','Кадр ведущей','Игрок 1','Игрок 2','Игрок 3','Общий план']" :href="'/studio/'+['mix','host','1','2','3','wide'][i]">{{label}} ↗</a></div></details>
</main>
<main v-else-if="locked" class="lockscreen"><form class="door" @submit.prevent="login(key)">
  <a href="/">← Игровая студия</a><img src="/brand/logo.webp" alt="PRODяк"><h1>{{host?'Пульт Ксюши':'Место игрока'}}</h1>
  <label>{{host?'Код ведущей':'Код места'}}<input v-model="key" type="password" autocomplete="current-password" required></label>
  <p v-if="player" class="muted">Откройте личную ссылку, которую выдала ведущая.</p>
  <p v-if="error" role="alert">{{error}}</p><button class="primary">Войти →</button></form></main>
<template v-else-if="s">
  <Host v-if="host" :s="s" :act="act" :busy="busy"/>
  <Studio v-else-if="studio" :s="s" :layout="path.split('/')[2]"/>
  <main v-else class="stage" :class="{participant:player}"><GameView :s="s" :video="!player"/>
    <section v-if="player" class="buzzer"><div><small>Ваше место</small><b>{{s.names[seat]}}</b></div><button :disabled="!allowed || busy" class="primary" @click="buzz">{{caption}} <kbd>Пробел</kbd></button></section>
  </main>
  <div v-if="!online" class="toast">Восстанавливаем связь…</div>
  <div v-else-if="error" class="toast" role="alert">{{error}} <button @click="error=''">Закрыть</button></div>
</template>
<div v-else class="loading" role="status">{{error || 'Подключение к игре…'}}</div>
</template>
