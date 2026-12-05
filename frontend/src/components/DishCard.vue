<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import type { Dish } from '../types/restaurant'
import { labels, tasteGroupNames } from '../types/restaurant'
import { money } from '../api/client'
const props=defineProps<{ dish: Dish; recommended?: boolean; position?:number; draftQty?:number; disabled?:boolean; actionLabel?:string; compactTastes?:boolean; rawTastes?:boolean; tasteGroups?:Record<string,string>; showDetailLink?:boolean }>()
defineEmits<{ add:[]; ackAdd:[]; remove:[]; evidence:[] }>()
const tasteTags=computed(()=>{
  const tags=new Map<string,string[]>()
  for(const taste of props.dish.tastes){
    const name=props.rawTastes ? taste.name : props.tasteGroups?.[taste.name] || tasteGroupNames[taste.name] || taste.name
    const descriptions=tags.get(name) || []
    tags.set(name,[...descriptions,taste.name])
  }
  return [...tags.entries()].slice(0, props.rawTastes ? undefined : 2)
})
const warningText=(w: NonNullable<Dish['conflict_warnings']>[number])=>typeof w==='string' ? w : w.detail
const hardUnavailable=computed(()=>['OUT_OF_STOCK','NOT_LISTED'].includes(props.dish.issue || ''))
const needsConflictAck=computed(()=>Boolean(!hardUnavailable.value && (props.dish.issue==='EXCLUSION_CONFLICT' || props.dish.conflict_warnings?.some(w=>typeof w==='string' ? w.includes('过敏') : w.blocking) || props.dish.allergy_matches?.length)))
</script>

<template>
  <article class="dish-card">
    <div class="dish-media">
      <span v-if="position" class="dish-position" :aria-label="'第'+position+'道'">{{ position }}</span>
      <span v-else-if="draftQty" class="dish-position dish-picked" :aria-label="'草稿已选'+draftQty+'份'">×{{ draftQty }}</span>
      <img v-if="dish.image_path" :src="dish.image_path" :alt="dish.name" loading="lazy">
      <div v-else class="drink-art" aria-hidden="true"><span></span></div>
      <strong class="dish-price">{{ money(dish.price_fen) }}<small>/{{ dish.serving_unit }}</small></strong>
    </div>
    <div class="dish-content">
      <div class="row between"><span class="meta">{{ dish.cuisine }} · {{ labels[dish.menu_category] }}</span>
        <span :class="['badge',dish.issue ? 'warn' : 'quiet']">{{ dish.issue ? labels[dish.issue] : '余 ' + dish.available_qty }}</span></div>
      <h3>
        <RouterLink v-if="showDetailLink" :to="`/dish/${dish.id}`" class="dish-title-link">{{ dish.name }}</RouterLink>
        <template v-else>{{ dish.name }}</template>
      </h3>
      <div class="tags">
        <span v-for="[name,details] in tasteTags" :key="name" class="tag" :title="details.join('、')">{{ name }}</span>
        <span v-if="dish.allergens.length" class="tag alert">含 {{ dish.allergens.join(' / ') }}</span>
        <span v-if="dish.allergy_matches?.length" class="tag alert">本桌过敏 · {{ dish.allergy_matches.join(' / ') }}</span>
        <span v-else-if="dish.diet_matches?.length" class="tag alert">本桌忌口</span>
        <span v-for="cw in (dish.conflict_warnings || []).slice(0,2)" :key="warningText(cw)" class="tag alert">⚠ {{ warningText(cw) }}</span>
        <span v-if="dish.composition" class="tag composition" :title="dish.composition">{{ dish.composition }}</span>
      </div>
      <div class="row between card-actions">
        <div class="row" style="gap:8px">
          <button type="button" class="link" @click="$emit('evidence')">配料与来源</button>
          <RouterLink v-if="showDetailLink" :to="`/dish/${dish.id}`" class="link">详情</RouterLink>
        </div>
        <div v-if="draftQty" class="row card-stepper">
          <button type="button" class="secondary small" aria-label="减少一份" :disabled="disabled" @click="$emit('remove')">−</button>
          <span class="meta">{{ draftQty }}</span>
          <button type="button" class="primary small" aria-label="再加一份" :disabled="disabled || hardUnavailable" @click="needsConflictAck ? $emit('ackAdd') : $emit('add')">＋</button>
        </div>
        <button v-else-if="needsConflictAck" type="button" class="primary small" :disabled="disabled" @click="$emit('ackAdd')">确认提醒并加菜</button>
        <button v-else type="button" class="primary small" :disabled="disabled || hardUnavailable" @click="$emit('add')">{{ actionLabel || (recommended ? '选择这道' : '加菜') }}</button>
      </div>
    </div>
  </article>
</template>
