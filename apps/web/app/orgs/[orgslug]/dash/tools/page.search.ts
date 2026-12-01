/**
 * 命令面板（Cmd+K）的搜索元数据。
 *
 * 图标用 Phosphor —— 菜单与搜索元数据是 Phosphor 的地盘，页面内部才用 Lucide。
 * 加新工具时在下面追加一条，并在 `locales/ext/*.json` 的 `search.<key>` 下
 * 补 description / keywords。
 */
import { Wrench, Pulse, FileText, GraduationCap, Robot, Graph, GitBranch, Briefcase, ChartBar } from '@phosphor-icons/react'
import type { SearchMeta } from '@/lib/dashboard-search/types'

export const searchMetas: SearchMeta[] = [
  {
    id: 'dash.tools.overview',
    titleKey: 'ext.overview.title',
    descriptionKey: 'ext.search.overview.description',
    keywordsKey: 'ext.search.overview.keywords',
    icon: Wrench,
    href: '/dash/tools',
    group: 'content',
  },
  {
    id: 'dash.tools.content',
    titleKey: 'ext.tools.content.title',
    descriptionKey: 'ext.search.content.description',
    keywordsKey: 'ext.search.content.keywords',
    icon: FileText,
    href: '/dash/tools/content',
    group: 'content',
  },
  {
    id: 'dash.tools.example',
    titleKey: 'ext.tools.example.title',
    descriptionKey: 'ext.search.example.description',
    keywordsKey: 'ext.search.example.keywords',
    icon: Pulse,
    href: '/dash/tools/example',
    group: 'content',
  },
  {
    id: 'dash.tools.learning',
    titleKey: 'ext.tools.learning.title',
    descriptionKey: 'ext.search.learning.description',
    keywordsKey: 'ext.search.learning.keywords',
    icon: GraduationCap,
    href: '/dash/tools/learning',
    group: 'content',
  },
  {
    id: 'dash.tools.tutor',
    titleKey: 'ext.tools.tutor.title',
    descriptionKey: 'ext.search.tutor.description',
    keywordsKey: 'ext.search.tutor.keywords',
    icon: Robot,
    href: '/dash/tools/tutor',
    group: 'content',
  },
  {
    id: 'dash.tools.knowledge',
    titleKey: 'ext.tools.knowledge.title',
    descriptionKey: 'ext.search.knowledge.description',
    keywordsKey: 'ext.search.knowledge.keywords',
    icon: Graph,
    href: '/dash/tools/knowledge',
    group: 'content',
  },
  {
    id: 'dash.tools.course-sync',
    titleKey: 'ext.tools.course_sync.title',
    descriptionKey: 'ext.search.course_sync.description',
    keywordsKey: 'ext.search.course_sync.keywords',
    icon: GitBranch,
    href: '/dash/tools/course-sync',
    group: 'content',
  },
  {
    id: 'dash.tools.cases',
    titleKey: 'ext.tools.cases.title',
    descriptionKey: 'ext.search.cases.description',
    keywordsKey: 'ext.search.cases.keywords',
    icon: Briefcase,
    href: '/dash/tools/cases',
    group: 'content',
  },
  {
    id: 'dash.tools.analytics',
    titleKey: 'ext.tools.analytics.title',
    descriptionKey: 'ext.search.analytics.description',
    keywordsKey: 'ext.search.analytics.keywords',
    icon: ChartBar,
    href: '/dash/tools/analytics',
    group: 'content',
  },
]
