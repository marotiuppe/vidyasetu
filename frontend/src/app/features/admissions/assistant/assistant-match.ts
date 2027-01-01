import { AssistantFaq, AssistantLanguage } from '../../../core/api/admission-assistant.api';

/** Splits on spaces and punctuation only, so Devanagari vowel signs (matras) stay inside words. */
const SEPARATORS = /[\s\p{P}\p{S}]+/u;

/** Filler words that say nothing about the topic, in English and Marathi. */
const STOP_WORDS = new Set([
  'a', 'an', 'and', 'are', 'at', 'be', 'can', 'do', 'does', 'for', 'how', 'i', 'in', 'is', 'it',
  'me', 'my', 'of', 'on', 'or', 'please', 'the', 'this', 'to', 'we', 'what', 'will', 'with', 'you',
  'your', 'आहे', 'आहेत', 'का', 'की', 'काय', 'कसे', 'मला', 'तुम्ही', 'आम्ही', 'या', 'ला', 'चे',
  'ची', 'चा', 'च्या', 'आणि', 'हे',
]);

/** Minimum length before two different words may count as the same word (plurals, endings). */
const PREFIX_MIN = 4;

/** Lower case, with punctuation and symbols turned into single spaces. */
export function normalize(text: string): string {
  return text.toLocaleLowerCase().split(SEPARATORS).filter(Boolean).join(' ');
}

/** Words of a text that carry meaning (stop words and one-letter pieces are dropped). */
function wordsOf(text: string): string[] {
  return normalize(text)
    .split(' ')
    .filter((w) => w.length > 1 && !STOP_WORDS.has(w));
}

/** Whether a visitor word and a stored word mean the same thing (exact, or one is the start of the other). */
function sameWord(visitor: string, stored: string): boolean {
  if (visitor === stored) return true;
  if (visitor.length < PREFIX_MIN || stored.length < PREFIX_MIN) return false;
  return visitor.startsWith(stored) || stored.startsWith(visitor);
}

/** Score one answer against the visitor's words. Zero means no match. */
function scoreFaq(visitorPadded: string, visitorWords: string[], faq: AssistantFaq): number {
  const stored = new Set(wordsOf(faq.question));
  const phrases = (faq.keywords ?? '')
    .split(',')
    .map((p) => normalize(p))
    .filter(Boolean);
  for (const phrase of phrases) for (const w of wordsOf(phrase)) stored.add(w);

  let score = 0;
  for (const word of visitorWords) {
    for (const s of stored) {
      if (sameWord(word, s)) {
        score += 1;
        break;
      }
    }
  }
  // A whole keyword phrase typed by the visitor is a strong signal ("fee structure").
  for (const phrase of phrases) {
    if (visitorPadded.includes(` ${phrase} `)) score += 2;
  }
  return score;
}

/** The answer that best fits what the visitor typed, or null when nothing fits. Ties keep the first. */
export function bestMatch(query: string, faqs: AssistantFaq[]): AssistantFaq | null {
  const visitorWords = [...new Set(wordsOf(query))];
  if (visitorWords.length === 0) return null;
  const visitorPadded = ` ${normalize(query)} `;
  let best: AssistantFaq | null = null;
  let bestScore = 0;
  for (const faq of faqs) {
    const score = scoreFaq(visitorPadded, visitorWords, faq);
    if (score > bestScore) {
      best = faq;
      bestScore = score;
    }
  }
  return best;
}

/** Answers written in the visitor's language; when the school has none in it, all answers are used. */
export function faqsFor(lang: AssistantLanguage, faqs: AssistantFaq[]): AssistantFaq[] {
  const mine = faqs.filter((f) => f.language === lang);
  return mine.length > 0 ? mine : faqs;
}
