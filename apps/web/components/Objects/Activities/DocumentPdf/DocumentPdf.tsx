import { useOrg } from '@components/Contexts/OrgContext'
import { getActivityMediaDirectory } from '@services/media/media'
import React, { useState } from 'react'
import { getActivityDocuments } from './documents'
import { useTranslation } from 'react-i18next'
/* --- SYSU-SAM --- */
import HtmlDemonstration, { HtmlDemoPills } from './HtmlDemonstration'
import { useCampusNetwork } from '@services/media/useCampusNetwork'
import { useSignedMediaUrls } from '@services/media/useSignedMediaUrls'
import CampusOnlyNotice from '@components/Objects/Media/CampusOnlyNotice'
/* --- SYSU-SAM END --- */

interface DocumentActivityProps {
  activity: any
  course: any
  orgUuid?: string
  className?: string
}

function DocumentActivity(props: DocumentActivityProps) {
  const { activity, className } = props
  const { t } = useTranslation()
  const [selectedFilename, setSelectedFilename] = useState('')
  const [interactiveFilename, setInteractiveFilename] = useState('')
  const documents = getActivityDocuments(activity)
  const selected = documents.find(({ filename }) => filename === selectedFilename) || documents[0]
  if (!selected) return null
  const { filename, name } = selected
  /* --- SYSU-SAM --- */
  const collection = documents.length > 1
  const htmlDocuments = documents.filter((item) => item.filename.endsWith('_documenthtml.txt'))
  const isHtml = filename.endsWith('_documenthtml.txt')
  const interactive = interactiveFilename === filename

  function selectDocument(next: string) {
    if (next === filename) return
    setSelectedFilename(next)
    setInteractiveFilename('')
  }

  const tabs = <HtmlDemoPills documents={htmlDocuments} filename={filename} select={selectDocument} />
  const preview = isHtml ? (
    <HtmlDemonstration
      activityUuid={activity.activity_uuid}
      item={selected}
      interactive={interactive}
      toggleInteraction={() => setInteractiveFilename(interactive ? '' : filename)}
      tabs={tabs}
      fitParent={Boolean(className)}
    />
  ) : (
    <DocumentPdfActivity key={filename} {...props} className={collection ? 'h-full w-full' : className} filename={filename} title={name} />
  )

  if (!collection && !isHtml) return preview

  return (
    <div className={className ?? 'sm:m-8 sm:mt-14 sm:rounded-md bg-white'}>
      <div className="flex h-full min-w-0 flex-col gap-2">
        {collection && htmlDocuments.length !== documents.length && (
          <label className="flex flex-wrap items-center gap-2 px-3 pt-3 text-sm font-medium text-gray-700">
            {t('dashboard.courses.structure.activity.document_file.select')}
            <select
              className="max-w-full rounded-md border border-gray-200 bg-white px-2 py-1"
              value={filename}
              onChange={(event) => selectDocument(event.target.value)}
            >
              {documents.map((item) => (
                <option key={item.filename} value={item.filename}>{item.name}</option>
              ))}
            </select>
          </label>
        )}
        {!isHtml && tabs}
        <div className={className ? 'min-h-0 flex-1' : isHtml ? undefined : 'h-[85vh] sm:h-[900px]'}>
          {preview}
        </div>
      </div>
    </div>
  )
  /* --- SYSU-SAM END --- */
}

function DocumentPdfActivity({
  activity, course, orgUuid, className, filename, title,
}: DocumentActivityProps & { filename: string; title: string }) {
  const org = useOrg() as any
  const resolvedOrgUuid = orgUuid || org?.org_uuid

  /* --- SYSU-SAM --- */
  // 跨域 iframe 加载失败不触发任何事件，等不到 onError，只能主动探。
  const campusNetwork = useCampusNetwork()
  // 重媒体分流：PDF 讲义换成「媒体域名 + 限时签名」，未启用时原样返回。
  const rawPdfUrl = getActivityMediaDirectory(
    resolvedOrgUuid,
    course?.course_uuid,
    activity.activity_uuid,
    filename,
    'documentpdf'
  )
  const signed = useSignedMediaUrls([rawPdfUrl])
  if (campusNetwork === 'unreachable') {
    return (
      <div className={className ?? 'm-0 sm:m-8 bg-zinc-900 sm:rounded-md mt-0 sm:mt-14'}>
        <div className={className ? 'w-full h-full' : 'sm:rounded-lg w-full h-[85vh] sm:h-[900px]'}>
          <CampusOnlyNotice variant="dark" />
        </div>
      </div>
    )
  }
  /* --- SYSU-SAM END --- */

  return (
    <div className={className ?? "m-0 sm:m-8 bg-zinc-900 sm:rounded-md mt-0 sm:mt-14"}>
      {/* --- SYSU-SAM: src 改走签名后的地址，其余不变 --- */}
      <iframe
        className={className ? "w-full h-full" : "sm:rounded-lg w-full h-[85vh] sm:h-[900px]"}
        src={signed.get(rawPdfUrl)}
        title={title}
      />
      {/* --- SYSU-SAM END --- */}
    </div>
  )
}

export default DocumentActivity
