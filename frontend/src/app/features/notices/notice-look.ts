import { NoticeCategory } from '../../core/api/notices.api';
import { IconName } from '../../core/ui/icon';

/** Round icon of each category, the same in the bell panel and on the noticeboard. */
export const LOOK: Record<NoticeCategory, { icon: IconName; tone: string }> = {
  general: { icon: 'megaphone', tone: 'tone-green' },
  academic: { icon: 'book', tone: 'tone-sky' },
  event: { icon: 'calendar', tone: 'tone-lavender' },
  holiday: { icon: 'calendar', tone: 'tone-peach' },
  urgent: { icon: 'bell', tone: 'tone-peach' },
};
