<script setup>
import {computed, onBeforeUnmount, ref, watch} from 'vue'
import {cachedClip, preconnectBackup} from './clip-cache.js'

const props = defineProps({src:String, backup:String, youtube:String, poster:String, autoplay:Boolean, sound:Boolean})
const source = ref('local')
const video = ref(null)
const blocked = ref(false)
const local = ref(cachedClip(props.src) || props.src)
const mediaUrl = computed(() => source.value === 'backup' ? props.backup : local.value)
const embedUrl = computed(() => `https://www.youtube.com/embed/${props.youtube}?autoplay=1&playsinline=1&mute=${props.sound ? 0 : 1}`)
let deadline
let resumeAt = 0

function stopTimeout() {
  clearTimeout(deadline)
  deadline = undefined
}

function switchSource(next) {
  stopTimeout()
  blocked.value = false
  source.value = next
}

function failover(player) {
  if (video.value !== player) return
  if (source.value !== 'local') return switchSource('failed')
  if (props.youtube && props.autoplay) return switchSource('youtube')
  resumeAt = player.currentTime
  switchSource(props.backup ? 'backup' : 'failed')
}

function watchBuffer(player) {
  if (deadline === undefined) deadline = setTimeout(() => failover(player), 2200)
}

async function start(player) {
  player.muted = !props.sound
  watchBuffer(player)
  try {
    await player.play()
    if (video.value === player) blocked.value = false
  } catch (error) {
    if (video.value !== player || error.name === 'AbortError') return
    if (error.name !== 'NotAllowedError') return failover(player)
    stopTimeout()
    blocked.value = true
    if (props.sound) {
      player.muted = true
      watchBuffer(player)
      try {
        await player.play()
      } catch (mutedError) {
        if (video.value === player && mutedError.name === 'NotAllowedError') stopTimeout()
      }
    }
  }
}

function startFromBeginning() {
  video.value.currentTime = 0
  start(video.value)
}

function retryLocal() {
  local.value = props.src
  resumeAt = 0
  switchSource('local')
}

watch(video, player => {
  if (!player) return
  if (source.value === 'local' && local.value === props.src) preconnectBackup(props.youtube, props.backup)
  if (source.value === 'backup' && resumeAt) player.currentTime = resumeAt
  if (props.autoplay) start(player)
  else watchBuffer(player)
}, {flush: 'post'})

onBeforeUnmount(stopTimeout)
</script>

<template>
  <div class="clip-player">
    <template v-if="source==='youtube'">
      <iframe class="clip" :src="embedUrl" title="Резервное видео на YouTube" allow="autoplay; fullscreen"
        referrerpolicy="strict-origin-when-cross-origin" allowfullscreen/>
      <button v-if="backup" type="button" class="clip-backup" @click="switchSource('backup')">Резервный MP4</button>
    </template>
    <div v-else-if="source==='failed'" class="clip-failed">
      <p role="status">Видео не загрузилось</p>
      <button type="button" @click="retryLocal">Повторить загрузку</button>
      <a v-if="youtube && sound" :href="'https://www.youtube.com/watch?v='+youtube" target="_blank" rel="noopener noreferrer">Открыть на YouTube ↗</a>
    </div>
    <template v-else>
      <video :key="source" ref="video" class="clip" :src="mediaUrl" :poster="poster" preload="auto" :muted="!sound"
        :controls="sound" playsinline @error="failover($event.currentTarget)" @playing="stopTimeout"
        @loadeddata="!autoplay && stopTimeout()" @waiting="!$event.currentTarget.paused && watchBuffer($event.currentTarget)"
        @pause="stopTimeout" @ended="stopTimeout"/>
      <button v-if="blocked" type="button" class="primary clip-start" @click="startFromBeginning">
        {{sound ? 'Включить звук и начать сначала' : 'Запустить видео'}}
      </button>
    </template>
  </div>
</template>
