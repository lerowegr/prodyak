<script setup>
import {onMounted,ref} from 'vue'

const props = defineProps({src:String, autoplay:Boolean, sound:Boolean})
const video = ref(null)
const blocked = ref(false)
const failed = ref(false)

async function start() {
  const player = video.value
  player.muted = !props.sound
  try {
    await player.play()
    blocked.value = false
  } catch {
    if (video.value !== player || player.error) return
    blocked.value = true
    if (props.sound) {
      player.muted = true
      await player.play().catch(() => {})
    }
  }
}

function startFromBeginning() {
  video.value.currentTime = 0
  start()
}

onMounted(() => {
  if (props.autoplay) start()
})
</script>

<template>
  <div v-if="!failed" class="clip-player">
    <video ref="video" class="clip" :src="src" preload="auto" :muted="!sound"
      :controls="sound" playsinline @error="failed=true"/>
    <button v-if="blocked" type="button" class="primary clip-start" @click="startFromBeginning">
      {{sound ? 'Включить звук и начать сначала' : 'Запустить видео'}}
    </button>
  </div>
  <p v-else role="status">Видеофайл недоступен на сервере</p>
</template>
