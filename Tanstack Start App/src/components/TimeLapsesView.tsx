import { useState } from 'react'
import videos from './timelapses.json'
import highlights from './highlights.json'

type Highlight = (typeof highlights.videos)[number]

// iPhone: a plain download lands in Files, so share the MP4 itself; the share sheet's "Save Video" puts it in Photos.
// Fetching first can use up Safari's tap permission, so a second tap shares the file that is already loaded.
function SaveToPhotos({ video }: { video: Highlight }) {
 const [file, setFile] = useState<File | null>(null)
 const [state, setState] = useState<'idle' | 'loading' | 'ready' | 'error'>('idle')
 const name = video.videoUrl.split('/').pop()!
 const share = async (f: File) => {
  try { await navigator.share({ files: [f], title: video.title }); setState('ready') }
  catch (e) { if ((e as Error).name !== 'AbortError') setState('ready') }
 }
 const onClick = async () => {
  if (file) return share(file)
  setState('loading')
  try {
   const blob = await (await fetch(video.videoUrl)).blob()
   const f = new File([blob], name, { type: 'video/mp4' })
   if (!navigator.canShare?.({ files: [f] })) {
    const a = document.createElement('a'); a.href = `${video.videoUrl}?download=1`; a.download = name; a.click()
    setState('idle'); return
   }
   setFile(f); setState('ready'); await share(f)
  } catch { setState('error') }
 }
 const label = state === 'loading' ? 'Preparing video…' : state === 'error' ? 'Try again' : file ? 'Tap to save to Photos' : 'Save to Photos'
 return <button type="button" className="highlight-save" onClick={onClick} disabled={state === 'loading'}>{label}</button>
}

function RaceHighlights() {
 const runners = [...new Set(highlights.videos.map(v => v.runner))]
 return <section className="highlights">
  <div className="highlights-heading"><h1>{highlights.title}</h1><p>{highlights.subtitle}</p></div>
  {runners.map(runner => {
   const takes = highlights.videos.filter(v => v.runner === runner)
   return <div className="highlight-group" key={runner}>
    <h2>{runner} <span>{takes[0].result}</span></h2>
    <div className="highlight-grid">{takes.map(video => <article className="highlight-card" key={video.id}>
     <video controls playsInline preload="none" poster={video.posterUrl} aria-label={video.title}><source src={video.videoUrl} type="video/mp4" /></video>
     <div className="highlight-details"><h3>{video.take}</h3><p>{video.description}</p>
      <div className="highlight-actions"><SaveToPhotos video={video} /><a className="highlight-download" href={`${video.videoUrl}?download=1`} download>Download MP4 ↓</a></div></div>
    </article>)}</div>
   </div>
  })}
  <p className="timelapse-note">{highlights.note}</p>
 </section>
}

export function TimeLapsesView() {
 return <main className="timelapses-page"><RaceHighlights /><div className="timelapses-grid">{videos.map(video=><article className={`timelapse-card ${video.height>video.width?'portrait':''}`} key={video.id}><video style={{aspectRatio:`${video.width} / ${video.height}`}} controls playsInline preload="none" poster={video.posterUrl} aria-label={video.title}><source src={video.videoUrl} type="video/mp4"/>Your browser does not support MP4 video. Use the download link below.</video><div className="timelapse-details"><div><h2>{video.title}</h2><p>{video.runCount} runs · {video.firstDate} – {video.lastDate} · {Math.round(video.durationSeconds)} seconds</p></div><a className="timelapse-download" href={video.videoUrl+'?download=1'} download>Download MP4 ↓</a></div><p className="timelapse-description">{video.description}</p></article>)}</div><p className="timelapse-note">Videos are dated snapshots of recorded Strava history. The weekly calendar advances when the video is regenerated; daily data imports do not re-encode video automatically.</p></main>
}
