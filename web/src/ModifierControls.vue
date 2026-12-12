<script setup>
import {computed,ref} from 'vue'

const props = defineProps({s:Object, act:Function, busy:Boolean})
const modifier = computed(() => props.s.modifier)
const source = ref(null)
const chosen = computed(() => modifier.value.source ?? source.value)
</script>

<template>
  <h2>Модификатор</h2>
  <template v-if="!modifier.targets.length">
    <label v-if="modifier.kind!=='penalty' && modifier.source===null">Кто выбрал карточку
      <select v-model="source">
        <option :value="null" disabled>Выберите участника</option>
        <option v-for="(name,i) in s.names" :key="i" :value="i">{{name}}</option>
      </select>
    </label>
    <p class="hint">{{modifier.kind==='penalty'?'Кого выбрал игрок?':modifier.kind==='pass'?'Кому передать вопрос?':'С кем поменяться счётом?'}}</p>
    <div class="assign">
      <button v-for="(name,i) in s.names" :key="i"
        :disabled="busy || (modifier.kind!=='penalty' && (chosen===null || chosen===i))"
        @click="act('modifier_apply',{seat:i,source:chosen})">{{name}}</button>
    </div>
  </template>
  <button v-else-if="modifier.kind==='penalty' && modifier.scored===false" class="primary" :disabled="busy" @click="act('modifier_score')">
    Списать {{modifier.points}} баллов
  </button>
  <button v-else class="primary" :disabled="busy" @click="act('modifier_continue')">
    {{modifier.kind==='pass'?'Показать вопрос':'Вернуться на поле →'}}
  </button>
</template>
