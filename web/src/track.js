export function trackName(card) {
  if (!card?.play_question_clip) return ''

  const answer = card.answer?.trim() || ''
  return answer.toLowerCase() === 'со звуком' ? '' : answer
}
