import {
  AcApDocManager,
  AcApPngConvertor,
  AcEdViewMode,
  type AcTrView2d
} from '@mlightcad/cad-simple-viewer'
import {
  type AcDbDatabase,
  AcGeBox2d,
  type AcDbEntity,
  type AcDbBlockTableRecord,
  type AcDbObjectId,
  type AcGePoint2dLike,
  type AcGePoint3dLike
} from '@mlightcad/data-model'

export interface CadRegionPoint {
  x: number
  y: number
  z?: number
}

export interface CadRegionBounds {
  min: CadRegionPoint
  max: CadRegionPoint
}

export interface CadRegionEntitySummary {
  objectId: string
  type: string
  layer: string
  bounds?: CadRegionBounds
  text?: string
  blockName?: string
  position?: CadRegionPoint
  rotation?: number
  attributes?: Record<string, string>
  sourceVersion?: string
  isMarkup?: boolean
}

export interface CadRegionPayload {
  schemaVersion: '1.0'
  regionId: string
  project: string
  drawingName: string
  layoutName?: string
  capturedAt: string
  bounds: CadRegionBounds
  selectedObjectIds: string[]
  contextObjectIds: string[]
  entities: CadRegionEntitySummary[]
  image: CadRegionImageMetadata
  imageDataUrl: string
  runId?: string
}

export interface CadRegionImageMetadata {
  resolutionStrategy: 'linear-entity-count-v1'
  contextEntityCount: number
  longSide: number
  width: number
  height: number
}

export interface CadRegionAnalysisResponse {
  regionId: string
  entityCount: number
  serverEntityCount?: number
  artifactDirectory?: string
  message?: string
}

export interface CadAutomaticRegionResponse {
  regionId: string
  entityCount: number
  bounds: CadRegionBounds
  response?: CadRegionAnalysisResponse
  error?: string
}

export interface CadRegionAnalysisOptions {
  endpoint: string
  project?: string
  contextMargin?: number
  automaticStrategy?: AutomaticRegionStrategy
}

export type AutomaticRegionStrategy =
  | 'native-structure-v3'
  | 'recursive-gap-v2'
  | 'grid-legacy-v1'

type EntityRecord = Record<string, unknown>

const DEFAULT_CONTEXT_MARGIN = 0.12
const AUTOMATIC_CONTEXT_MARGIN = 0.04
const MIN_EXPORT_LONG_SIDE = 2048
const REFERENCE_ENTITY_COUNT = 1800
const REFERENCE_EXPORT_LONG_SIDE = 4096
const MAX_EXPORT_LONG_SIDE = 6144
const EXPORT_SIZE_STEP = 256

export class CadRegionAnalysisController {
  private readonly endpoint: string
  private project: string
  private runId = createRunId()
  private readonly contextMargin: number
  private isCompositeDrawing: boolean
  private automaticStrategy: AutomaticRegionStrategy
  private compositeSnapshotIndex?: CompositeSnapshotIndex

  constructor(options: CadRegionAnalysisOptions) {
    this.endpoint = options.endpoint
    this.project = options.project?.trim() ?? ''
    this.contextMargin = options.contextMargin ?? DEFAULT_CONTEXT_MARGIN
    this.isCompositeDrawing = this.isProjectCDrawing()
    this.automaticStrategy = options.automaticStrategy ?? 'native-structure-v3'
  }

  setProject(project: string): void {
    this.project = project.trim()
    this.isCompositeDrawing = this.isProjectCDrawing()
  }

  getProject(): string {
    return this.project
  }

  setRunId(runId: string): void {
    this.runId = runId.trim()
  }

  private isProjectCDrawing(): boolean {
    return /项目C|图纸版本对比/i.test(this.project)
  }

  getAutomaticStrategy(): AutomaticRegionStrategy {
    return this.automaticStrategy
  }

  toggleAutomaticStrategy(): AutomaticRegionStrategy {
    const strategies: AutomaticRegionStrategy[] = [
      'native-structure-v3',
      'recursive-gap-v2',
      'grid-legacy-v1'
    ]
    const currentIndex = strategies.indexOf(this.automaticStrategy)
    this.automaticStrategy = strategies[(currentIndex + 1) % strategies.length]
    return this.automaticStrategy
  }


  async analyzeSelection(): Promise<CadRegionAnalysisResponse> {
    const manager = AcApDocManager.instance
    const view = manager.curView as AcTrView2d
    const document = manager.curDocument
    const selectedObjectIds = view.selectionSet.ids

    if (selectedObjectIds.length === 0) {
      throw new Error('请先使用选择工具框选柜体或回路。')
    }

    const database = document.database
    const selectionBounds = this.isCompositeDrawing || isCompositeDatabase(database)
      ? boundsForSnapshots(
          this.getCompositeSnapshotIndex(database).filter(snapshot =>
            selectedObjectIds.includes(snapshot.rootObjectId)
          )
        )
      : calculateEntityBounds(
          selectedObjectIds
            .map(objectId => database.tables.blockTable.getEntityById(objectId))
            .filter((entity): entity is AcDbEntity => entity !== undefined)
        )

    if (selectionBounds.isEmpty()) {
      throw new Error('选中图元没有可用的几何范围。')
    }

    const captureBounds = expandBounds(selectionBounds, this.contextMargin)
    return this.analyzeBounds(captureBounds, selectedObjectIds, 'manual')
  }

  async captureManualRegions(): Promise<CadAutomaticRegionResponse[]> {
    const candidates = await this.showManualRegionCapture()
    if (candidates.length === 0) {
      throw new Error('已取消手工多框识别，没有确认任何区域。')
    }
    return this.processAutomaticRegions(candidates)
  }

  async previewAutomaticRegions(): Promise<CadAutomaticRegionResponse[]> {
    const candidates = await detectAutomaticRegionCandidates(
      AcApDocManager.instance.curDocument.database,
      this.automaticStrategy
    )
    if (candidates.length === 0) {
      throw new Error('没有检测到足够独立的图框或电柜候选区域。')
    }

    const selected = await this.showAutomaticCandidatePreview(candidates)
    if (selected.length === 0) {
      throw new Error('已取消自动识别，没有确认任何候选区域。')
    }
    return this.processAutomaticRegions(selected)
  }
  async analyzeAutomaticRegions(): Promise<CadAutomaticRegionResponse[]> {
    const candidates = await detectAutomaticRegionCandidates(
      AcApDocManager.instance.curDocument.database,
      this.automaticStrategy
    )
    if (candidates.length === 0) {
      throw new Error('没有检测到足够独立的图框或电柜候选区域。')
    }
    return this.processAutomaticRegions(candidates)
  }

  private async processAutomaticRegions(
    candidates: AutomaticRegionCandidate[]
  ): Promise<CadAutomaticRegionResponse[]> {
    const results: CadAutomaticRegionResponse[] = []
    for (const [index, candidate] of candidates.entries()) {
      const bounds = expandBounds(candidate.bounds, AUTOMATIC_CONTEXT_MARGIN)
      const regionId = `auto_${String(index + 1).padStart(2, '0')}`
      try {
        const response = await this.analyzeBounds(
          bounds,
          candidate.objectIds,
          'automatic',
          regionId
        )
        results.push({
          regionId: response.regionId,
          entityCount: candidate.objectIds.length,
          bounds: serializeBounds(bounds),
          response
        })
      } catch (error) {
        results.push({
          regionId,
          entityCount: candidate.objectIds.length,
          bounds: serializeBounds(bounds),
          error: error instanceof Error ? error.message : String(error)
        })
      }
    }
    return results
  }

  private showAutomaticCandidatePreview(
    candidates: AutomaticRegionCandidate[]
  ): Promise<AutomaticRegionCandidate[]> {
    const view = AcApDocManager.instance.curView as AcTrView2d
    const canvas = view.canvas
    const overlay = document.createElement('div')
    const boxesLayer = document.createElement('div')
    overlay.appendChild(boxesLayer)
    overlay.style.position = 'fixed'
    overlay.style.zIndex = '1200'
    overlay.style.pointerEvents = 'none'
    boxesLayer.style.position = 'absolute'
    boxesLayer.style.inset = '0'
    boxesLayer.style.pointerEvents = 'none'

    const activeCandidates = candidates.slice()
    const panel = document.createElement('div')
    panel.style.position = 'fixed'
    panel.style.right = '24px'
    panel.style.top = '72px'
    panel.style.zIndex = '1201'
    panel.style.display = 'flex'
    panel.style.gap = '8px'
    panel.style.alignItems = 'center'
    panel.style.padding = '10px 12px'
    panel.style.borderRadius = '8px'
    panel.style.background = 'rgba(17, 24, 39, 0.94)'
    panel.style.color = '#ffffff'
    panel.style.fontSize = '13px'
    panel.style.pointerEvents = 'auto'

    const countLabel = document.createElement('span')
    const selectAll = document.createElement('button')
    selectAll.textContent = '恢复全部'
    const addBox = document.createElement('button')
    addBox.textContent = '添加框'
    const confirm = document.createElement('button')
    confirm.textContent = '确认生成'
    const cancel = document.createElement('button')
    cancel.textContent = '取消预览'
    for (const button of [selectAll, addBox, confirm, cancel]) {
      button.style.padding = '5px 8px'
      button.style.border = '1px solid #9ca3af'
      button.style.borderRadius = '4px'
      button.style.cursor = 'pointer'
    }
    panel.append(countLabel, selectAll, addBox, confirm, cancel)

    let addMode = false
    let drawingStart: { x: number; y: number } | undefined
    let drawingPreview: HTMLDivElement | undefined

    const updateOverlayBounds = () => {
      const rect = canvas.getBoundingClientRect()
      overlay.style.left = `${rect.left}px`
      overlay.style.top = `${rect.top}px`
      overlay.style.width = `${rect.width}px`
      overlay.style.height = `${rect.height}px`
      renderBoxes()
    }

    const renderBoxes = () => {
      boxesLayer.replaceChildren()
      countLabel.textContent = addMode
        ? `候选区域 ${activeCandidates.length} 个：拖拽添加新框`
        : `候选区域 ${activeCandidates.length} 个：点击框右上角删除`
      for (const [index, candidate] of activeCandidates.entries()) {
        const bounds = expandBounds(candidate.bounds, AUTOMATIC_CONTEXT_MARGIN)
        const min = view.worldToScreen(bounds.min)
        const max = view.worldToScreen(bounds.max)
        const left = Math.min(min.x, max.x)
        const top = Math.min(min.y, max.y)
        const width = Math.abs(max.x - min.x)
        const height = Math.abs(max.y - min.y)
        const box = document.createElement('div')
        box.style.position = 'absolute'
        box.style.left = `${left}px`
        box.style.top = `${top}px`
        box.style.width = `${Math.max(width, 8)}px`
        box.style.height = `${Math.max(height, 8)}px`
        box.style.border = '2px solid #22c55e'
        box.style.background = 'rgba(34, 197, 94, 0.08)'
        box.style.boxSizing = 'border-box'
        box.style.pointerEvents = 'none'

        const label = document.createElement('span')
        label.textContent = String(index + 1)
        label.style.position = 'absolute'
        label.style.left = '2px'
        label.style.top = '2px'
        label.style.padding = '1px 4px'
        label.style.color = '#ffffff'
        label.style.background = '#16a34a'
        label.style.fontSize = '12px'
        label.style.fontWeight = '700'

        const remove = document.createElement('button')
        remove.textContent = '×'
        remove.title = `删除候选区域 ${index + 1}`
        remove.style.position = 'absolute'
        remove.style.right = '2px'
        remove.style.top = '2px'
        remove.style.width = '22px'
        remove.style.height = '22px'
        remove.style.padding = '0'
        remove.style.border = '0'
        remove.style.borderRadius = '4px'
        remove.style.color = '#ffffff'
        remove.style.background = '#dc2626'
        remove.style.fontSize = '18px'
        remove.style.lineHeight = '20px'
        remove.style.cursor = 'pointer'
        remove.style.pointerEvents = 'auto'
        remove.addEventListener('click', event => {
          event.stopPropagation()
          activeCandidates.splice(index, 1)
          renderBoxes()
        })

        box.append(label, remove)
        boxesLayer.appendChild(box)
      }
    }

    const pointFromEvent = (event: MouseEvent) => {
      return view.viewportToCanvas({ x: event.clientX, y: event.clientY })
    }

    const updateDrawingPreview = (point: { x: number; y: number }) => {
      if (!drawingStart) return
      const left = Math.min(drawingStart.x, point.x)
      const top = Math.min(drawingStart.y, point.y)
      const width = Math.abs(point.x - drawingStart.x)
      const height = Math.abs(point.y - drawingStart.y)
      if (!drawingPreview) {
        drawingPreview = document.createElement('div')
        drawingPreview.style.position = 'absolute'
        drawingPreview.style.border = '2px dashed #facc15'
        drawingPreview.style.background = 'rgba(250, 204, 21, 0.12)'
        drawingPreview.style.pointerEvents = 'none'
        boxesLayer.appendChild(drawingPreview)
      }
      drawingPreview.style.left = `${left}px`
      drawingPreview.style.top = `${top}px`
      drawingPreview.style.width = `${Math.max(width, 1)}px`
      drawingPreview.style.height = `${Math.max(height, 1)}px`
    }

    const onMouseDown = (event: MouseEvent) => {
      if (!addMode || event.button !== 0) return
      event.preventDefault()
      event.stopPropagation()
      drawingStart = pointFromEvent(event)
    }

    const onMouseMove = (event: MouseEvent) => {
      if (!addMode || !drawingStart) return
      event.preventDefault()
      event.stopPropagation()
      updateDrawingPreview(pointFromEvent(event))
    }

    const onMouseUp = (event: MouseEvent) => {
      if (!addMode || !drawingStart) return
      event.preventDefault()
      event.stopPropagation()
      const start = drawingStart
      const end = pointFromEvent(event)
      drawingStart = undefined
      drawingPreview?.remove()
      drawingPreview = undefined
      if (Math.abs(end.x - start.x) < 8 || Math.abs(end.y - start.y) < 8) return

      const bounds = new AcGeBox2d()
        .expandByPoint(view.screenToWorld(start))
        .expandByPoint(view.screenToWorld(end))
      const objectIds = this.resolveManualRegionObjectIds(view, bounds)
      activeCandidates.push({ bounds, objectIds })
      renderBoxes()
    }

    const onViewChanged = () => updateOverlayBounds()
    view.events.viewChanged.addEventListener(onViewChanged)
    document.body.append(overlay, panel)
    updateOverlayBounds()

    const cleanup = () => {
      view.events.viewChanged.removeEventListener(onViewChanged)
      canvas.removeEventListener('mousedown', onMouseDown)
      canvas.removeEventListener('mousemove', onMouseMove)
      canvas.removeEventListener('mouseup', onMouseUp)
      overlay.remove()
      panel.remove()
    }
    selectAll.onclick = () => {
      const original = candidates.filter(candidate => !activeCandidates.includes(candidate))
      activeCandidates.push(...original)
      activeCandidates.sort((left, right) => candidates.indexOf(left) - candidates.indexOf(right))
      renderBoxes()
    }
    addBox.onclick = () => {
      addMode = !addMode
      addBox.textContent = addMode ? '结束添加' : '添加框'
      canvas.style.cursor = addMode ? 'crosshair' : ''
      drawingStart = undefined
      drawingPreview?.remove()
      drawingPreview = undefined
      renderBoxes()
    }

    canvas.addEventListener('mousedown', onMouseDown)
    canvas.addEventListener('mousemove', onMouseMove)
    canvas.addEventListener('mouseup', onMouseUp)

    return new Promise(resolve => {
      confirm.onclick = () => {
        const result = activeCandidates.slice()
        cleanup()
        resolve(result)
      }
      cancel.onclick = () => {
        cleanup()
        resolve([])
      }
    })
  }
  private async analyzeBounds(
    captureBounds: AcGeBox2d,
    selectedObjectIds: AcDbObjectId[],
    source: 'manual' | 'automatic',
    regionIdOverride?: string
  ): Promise<CadRegionAnalysisResponse> {
    const manager = AcApDocManager.instance
    const view = manager.curView as AcTrView2d
    const document = manager.curDocument
    const database = document.database
    const isComposite = this.isCompositeDrawing || isCompositeDatabase(database)
    const contextObjectIds = isComposite
      ? this.getCompositeSnapshotIndex(database)
          .filter(snapshot => intersectsSnapshot(captureBounds, snapshot))
          .map(snapshot => snapshot.rootObjectId)
      : collectRegionObjectIds(view, captureBounds)
    const uniqueContextObjectIds = [...new Set(contextObjectIds)]
    const snapshots = isComposite
      ? this.getCompositeSnapshotIndex(database).filter(snapshot =>
          intersectsSnapshot(captureBounds, snapshot)
        )
      : uniqueContextObjectIds
          .map(objectId => database.tables.blockTable.getEntityById(objectId))
          .filter((entity): entity is AcDbEntity => entity !== undefined)
          .map(entity => snapshotFromEntity(entity))
    const entities = snapshots.map(snapshot => summarizeSnapshot(snapshot))
    const image = resolveImageMetadata(captureBounds, snapshots.length)
    const imageDataUrl = captureRegionImage(captureBounds, image.longSide)
    const regionId = regionIdOverride
      ? `${regionIdOverride}_${createRegionId().replace(/^region_/, '')}`
      : createRegionId()
    const payload: CadRegionPayload = {
      schemaVersion: '1.0',
      regionId,
      project: this.project,
      drawingName: document.fileName,
      layoutName: resolveActiveLayoutName(database),
      capturedAt: new Date().toISOString(),
      bounds: serializeBounds(captureBounds),
      selectedObjectIds: selectedObjectIds.map(String),
      contextObjectIds: uniqueContextObjectIds.map(String),
      entities,
      image,
      imageDataUrl,
      runId: this.runId
    }

    void source

    try {
      return await submitRegion(this.endpoint, payload)
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error)
      throw new Error(`区域保存到后端失败，请确认后端服务正在运行：${message}`)
    }
  }

  private showManualRegionCapture(): Promise<AutomaticRegionCandidate[]> {
    const view = AcApDocManager.instance.curView as AcTrView2d
    const canvas = view.canvas
    const overlay = document.createElement('div')
    const boxesLayer = document.createElement('div')
    const captureLayer = document.createElement('div')
    overlay.append(boxesLayer, captureLayer)
    overlay.style.position = 'fixed'
    overlay.style.zIndex = '1200'
    overlay.style.pointerEvents = 'none'
    boxesLayer.style.position = 'absolute'
    boxesLayer.style.inset = '0'
    boxesLayer.style.pointerEvents = 'none'
    captureLayer.style.position = 'absolute'
    captureLayer.style.inset = '0'
    captureLayer.style.pointerEvents = 'none'
    captureLayer.style.cursor = 'default'
    captureLayer.style.zIndex = '1'
    boxesLayer.style.zIndex = '2'

    const candidates: AutomaticRegionCandidate[] = []
    const removedCandidates: AutomaticRegionCandidate[] = []
    let drawingStart: { x: number; y: number } | undefined
    let drawingPreview: HTMLDivElement | undefined

    const panel = document.createElement('div')
    panel.style.position = 'fixed'
    panel.style.right = '360px'
    panel.style.top = '72px'
    panel.style.zIndex = '1201'
    panel.style.display = 'flex'
    panel.style.gap = '8px'
    panel.style.alignItems = 'center'
    panel.style.padding = '10px 12px'
    panel.style.borderRadius = '8px'
    panel.style.background = 'rgba(17, 24, 39, 0.94)'
    panel.style.color = '#ffffff'
    panel.style.fontSize = '13px'
    panel.style.pointerEvents = 'auto'

    const countLabel = document.createElement('span')
    const restore = document.createElement('button')
    restore.textContent = '恢复全部'
    const confirm = document.createElement('button')
    confirm.textContent = '确认生成'
    const cancel = document.createElement('button')
    cancel.textContent = '取消框选'
    for (const button of [restore, confirm, cancel]) {
      button.style.padding = '5px 8px'
      button.style.border = '1px solid #9ca3af'
      button.style.borderRadius = '4px'
      button.style.cursor = 'pointer'
    }
    panel.append(countLabel, restore, confirm, cancel)

    const updateOverlayBounds = () => {
      const rect = canvas.getBoundingClientRect()
      overlay.style.left = `${rect.left}px`
      overlay.style.top = `${rect.top}px`
      overlay.style.width = `${rect.width}px`
      overlay.style.height = `${rect.height}px`
      renderBoxes()
    }

    const renderBox = (
      bounds: AcGeBox2d,
      index: number,
      onRemove: () => void
    ) => {
      const min = view.worldToScreen(bounds.min)
      const max = view.worldToScreen(bounds.max)
      const box = document.createElement('div')
      box.style.position = 'absolute'
      box.style.left = `${Math.min(min.x, max.x)}px`
      box.style.top = `${Math.min(min.y, max.y)}px`
      box.style.width = `${Math.max(Math.abs(max.x - min.x), 8)}px`
      box.style.height = `${Math.max(Math.abs(max.y - min.y), 8)}px`
      box.style.border = '2px solid #22c55e'
      box.style.background = 'rgba(34, 197, 94, 0.08)'
      box.style.boxSizing = 'border-box'
      box.style.pointerEvents = 'none'

      const label = document.createElement('span')
      label.textContent = String(index + 1)
      label.style.position = 'absolute'
      label.style.left = '2px'
      label.style.top = '2px'
      label.style.padding = '1px 4px'
      label.style.color = '#ffffff'
      label.style.background = '#16a34a'
      label.style.fontSize = '12px'
      label.style.fontWeight = '700'

      const remove = document.createElement('button')
      remove.textContent = '×'
      remove.title = `删除手工区域 ${index + 1}`
      remove.style.position = 'absolute'
      remove.style.right = '2px'
      remove.style.top = '2px'
      remove.style.width = '22px'
      remove.style.height = '22px'
      remove.style.padding = '0'
      remove.style.border = '0'
      remove.style.borderRadius = '4px'
      remove.style.color = '#ffffff'
      remove.style.background = '#dc2626'
      remove.style.fontSize = '18px'
      remove.style.lineHeight = '20px'
      remove.style.cursor = 'pointer'
      remove.style.pointerEvents = 'auto'
      remove.addEventListener('click', event => {
        event.stopPropagation()
        onRemove()
        renderBoxes()
      })

      box.append(label, remove)
      boxesLayer.appendChild(box)
    }

    const renderBoxes = () => {
      boxesLayer.replaceChildren()
      countLabel.textContent = `手工区域 ${candidates.length} 个：选择工具框选，手掌工具平移`
      candidates.forEach((candidate, index) => {
        renderBox(candidate.bounds, index, () => {
          const removed = candidates.splice(index, 1)
          removedCandidates.push(...removed)
        })
      })
    }

    const updateDrawingPreview = (point: { x: number; y: number }) => {
      if (!drawingStart) return
      const left = Math.min(drawingStart.x, point.x)
      const top = Math.min(drawingStart.y, point.y)
      const width = Math.abs(point.x - drawingStart.x)
      const height = Math.abs(point.y - drawingStart.y)
      if (!drawingPreview) {
        drawingPreview = document.createElement('div')
        drawingPreview.style.position = 'absolute'
        drawingPreview.style.border = '2px dashed #facc15'
        drawingPreview.style.background = 'rgba(250, 204, 21, 0.12)'
        drawingPreview.style.pointerEvents = 'none'
        boxesLayer.appendChild(drawingPreview)
      }
      drawingPreview.style.left = `${left}px`
      drawingPreview.style.top = `${top}px`
      drawingPreview.style.width = `${Math.max(width, 1)}px`
      drawingPreview.style.height = `${Math.max(height, 1)}px`
    }

    const pointFromEvent = (event: MouseEvent) => {
      return view.viewportToCanvas({ x: event.clientX, y: event.clientY })
    }

    const onMouseDown = (event: MouseEvent) => {
      if (view.mode !== AcEdViewMode.SELECTION) return
      if (event.button !== 0) return
      event.preventDefault()
      drawingStart = pointFromEvent(event)
    }
    const onMouseMove = (event: MouseEvent) => {
      if (view.mode !== AcEdViewMode.SELECTION) return
      if (!drawingStart) return
      event.preventDefault()
      updateDrawingPreview(pointFromEvent(event))
    }
    const onMouseUp = (event: MouseEvent) => {
      if (view.mode !== AcEdViewMode.SELECTION) return
      if (!drawingStart) return
      event.preventDefault()
      const start = drawingStart
      const end = pointFromEvent(event)
      drawingStart = undefined
      drawingPreview?.remove()
      drawingPreview = undefined

      if (Math.abs(end.x - start.x) < 8 || Math.abs(end.y - start.y) < 8) return
      const bounds = new AcGeBox2d()
        .expandByPoint(view.screenToWorld(start))
        .expandByPoint(view.screenToWorld(end))
      const objectIds = this.resolveManualRegionObjectIds(view, bounds)
      if (objectIds.length === 0) return
      candidates.push({ bounds, objectIds })
      renderBoxes()
    }

    canvas.addEventListener('mousedown', onMouseDown)
    canvas.addEventListener('mousemove', onMouseMove)
    canvas.addEventListener('mouseup', onMouseUp)
    document.body.append(overlay, panel)
    updateOverlayBounds()

    const onViewChanged = () => updateOverlayBounds()
    view.events.viewChanged.addEventListener(onViewChanged)
    const cleanup = () => {
      view.events.viewChanged.removeEventListener(onViewChanged)
      canvas.removeEventListener('mousedown', onMouseDown)
      canvas.removeEventListener('mousemove', onMouseMove)
      canvas.removeEventListener('mouseup', onMouseUp)
      view.selectionSet.clear()
      overlay.remove()
      panel.remove()
    }

    restore.onclick = () => {
      candidates.push(...removedCandidates.splice(0))
      renderBoxes()
    }

    return new Promise(resolve => {
      confirm.onclick = () => {
        const result = candidates.slice()
        cleanup()
        resolve(result)
      }
      cancel.onclick = () => {
        cleanup()
        resolve([])
      }
    })
  }

  private resolveManualRegionObjectIds(
    view: AcTrView2d,
    bounds: AcGeBox2d
  ): AcDbObjectId[] {
    if (this.isCompositeDrawing || isCompositeDatabase(AcApDocManager.instance.curDocument.database)) {
      return [
        ...new Set(
          this.getCompositeSnapshotIndex(AcApDocManager.instance.curDocument.database)
            .filter(snapshot => intersectsSnapshot(bounds, snapshot))
            .map(snapshot => snapshot.rootObjectId)
        )
      ]
    }
    return collectRegionObjectIds(view, bounds)
  }

  private getCompositeSnapshotIndex(database: AcDbDatabase): CompositeSnapshot[] {
    if (
      this.compositeSnapshotIndex?.database === database &&
      this.compositeSnapshotIndex.spaceId === database.currentSpaceId
    ) {
      return this.compositeSnapshotIndex.snapshots
    }

    const snapshots = collectCompositeSnapshots(database)
    this.compositeSnapshotIndex = {
      database,
      spaceId: database.currentSpaceId,
      snapshots
    }
    return snapshots
  }
}


interface CompositeSnapshot {
  entity: AcDbEntity
  bounds: AcGeBox2d
  rootObjectId: AcDbObjectId
  sourceVersion?: string
  isMarkup: boolean
}

interface CompositeSnapshotIndex {
  database: AcDbDatabase
  spaceId: AcDbObjectId
  snapshots: CompositeSnapshot[]
}

type MatrixLike = { elements?: ArrayLike<number> }

function getCompositeRootSpaces(database: AcDbDatabase): AcDbBlockTableRecord[] {
  const spaces: AcDbBlockTableRecord[] = []
  const active = getActiveLayoutBlock(database)
  if (active) spaces.push(active)
  const modelSpace = database.tables.blockTable.modelSpace
  if (!spaces.includes(modelSpace)) spaces.push(modelSpace)
  return spaces
}

function isCompositeDatabase(database: AcDbDatabase): boolean {
  for (const space of getCompositeRootSpaces(database)) {
    for (const entity of space.newIterator()) {
      if (/^DWG[12]$/i.test(getBlockName(entity))) return true
    }
  }
  return false
}

function collectCompositeSnapshots(database: AcDbDatabase): CompositeSnapshot[] {
  const spaces = getCompositeRootSpaces(database)
  if (spaces.length === 0) return []
  const output: CompositeSnapshot[] = []
  const visitedRootIds = new Set<AcDbObjectId>()
  for (const active of spaces) {
    if (visitedRootIds.has(active.objectId)) continue
    visitedRootIds.add(active.objectId)
    for (const entity of active.newIterator()) {
    const rootName = getBlockName(entity)
    if (isMarkupLayer(entity.layer)) continue
    if (isBlockReferenceLike(entity)) {
      const block = resolveBlockRecord(entity, database)
      if (block) {
        visitCompositeBlock(
          block,
          getInsertionMatrix(entity),
          entity.objectId,
          /^DWG[12]$/i.test(rootName) ? rootName : undefined,
          output,
          database,
          new Set<AcDbObjectId>()
        )
        continue
      }
    }
    const snapshot = snapshotFromEntity(entity)
    if (!snapshot.bounds.isEmpty()) output.push(snapshot)
    }
  }
  return output.filter(snapshot => !snapshot.isMarkup)
}

function visitCompositeBlock(
  block: AcDbBlockTableRecord,
  parentMatrix: MatrixLike,
  rootObjectId: AcDbObjectId,
  sourceVersion: string | undefined,
  output: CompositeSnapshot[],
  database: AcDbDatabase,
  stack: Set<AcDbObjectId>
): void {
  if (stack.has(block.objectId)) return
  stack.add(block.objectId)
  for (const entity of block.newIterator()) {
    if (isMarkupLayer(entity.layer)) continue
    if (isBlockReferenceLike(entity)) {
      const nested = resolveBlockRecord(entity, database)
      if (nested) {
        visitCompositeBlock(
          nested,
          multiplyMatrices(parentMatrix, getInsertionMatrix(entity)),
          rootObjectId,
          sourceVersion,
          output,
          database,
          stack
        )
        continue
      }
    }
    const snapshot = snapshotFromEntity(
      entity,
      parentMatrix,
      rootObjectId,
      sourceVersion
    )
    if (!snapshot.bounds.isEmpty()) output.push(snapshot)
  }
  stack.delete(block.objectId)
}

function snapshotFromEntity(
  entity: AcDbEntity,
  matrix: MatrixLike = identityMatrix(),
  rootObjectId: AcDbObjectId = entity.objectId,
  sourceVersion?: string
): CompositeSnapshot {
  const extents = entity.geometricExtents
  const bounds = transformBounds(toBox2d(extents), matrix)
  return {
    entity,
    bounds,
    rootObjectId,
    sourceVersion,
    isMarkup: isMarkupLayer(entity.layer)
  }
}

function summarizeSnapshot(snapshot: CompositeSnapshot): CadRegionEntitySummary {
  const summary = summarizeEntity(snapshot.entity)
  summary.bounds = serializeBounds(snapshot.bounds)
  if (snapshot.sourceVersion) summary.sourceVersion = snapshot.sourceVersion
  summary.isMarkup = snapshot.isMarkup
  return summary
}

function boundsForSnapshots(snapshots: CompositeSnapshot[]): AcGeBox2d {
  const bounds = new AcGeBox2d()
  for (const snapshot of snapshots) {
    bounds.expandByPoint(snapshot.bounds.min)
    bounds.expandByPoint(snapshot.bounds.max)
  }
  return bounds
}

function intersectsSnapshot(bounds: AcGeBox2d, snapshot: CompositeSnapshot): boolean {
  return intersectsBounds(bounds, snapshot.bounds)
}

function intersectsBounds(left: AcGeBox2d, right: AcGeBox2d): boolean {
  return !(
    left.max.x < right.min.x ||
    left.min.x > right.max.x ||
    left.max.y < right.min.y ||
    left.min.y > right.max.y
  )
}

function isMarkupLayer(layer: string): boolean {
  return /markup|revision|修订|批注/i.test(layer)
}

function getBlockName(entity: AcDbEntity): string {
  const record = entity as unknown as EntityRecord
  const directBlock = record.blockTableRecord as AcDbBlockTableRecord | undefined
  return firstString(record, ['blockName', 'name', 'blockTableRecordName']) ??
    firstString(
      directBlock as unknown as EntityRecord | undefined,
      ['name', 'blockName']
    ) ??
    ''
}

function isBlockReferenceLike(entity: AcDbEntity): boolean {
  const record = entity as unknown as EntityRecord
  return /^(INSERT|BlockReference)$/i.test(entity.type) ||
    typeof record.getFullInsertionTransform === 'function' ||
    record.blockTableRecord != null ||
    typeof record.blockName === 'string'
}

function resolveBlockRecord(entity: AcDbEntity, database: AcDbDatabase): AcDbBlockTableRecord | undefined {
  const record = entity as unknown as EntityRecord
  const direct = record.blockTableRecord as AcDbBlockTableRecord | undefined
  if (direct && typeof (direct as unknown as EntityRecord).newIterator === 'function') {
    return direct
  }
  const name = getBlockName(entity)
  return name ? database.tables.blockTable.getAt(name) : undefined
}

function identityMatrix(): MatrixLike {
  return { elements: [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1] }
}

function getInsertionMatrix(entity: AcDbEntity): MatrixLike {
  const record = entity as unknown as EntityRecord
  if (typeof record.getFullInsertionTransform === 'function') {
    return record.getFullInsertionTransform() as MatrixLike
  }
  const blockTransform = record.blockTransform as MatrixLike | undefined
  if (blockTransform?.elements) return blockTransform
  return identityMatrix()
}

function multiplyMatrices(left: MatrixLike, right: MatrixLike): MatrixLike {
  const a = left.elements ?? []
  const b = right.elements ?? []
  const out = new Array<number>(16).fill(0)
  for (let row = 0; row < 4; row += 1) {
    for (let column = 0; column < 4; column += 1) {
      for (let k = 0; k < 4; k += 1) {
        out[row * 4 + column] += Number(a[row * 4 + k] ?? 0) * Number(b[k * 4 + column] ?? 0)
      }
    }
  }
  return { elements: out }
}

function toBox2d(extents: { min: { x: number; y: number }; max: { x: number; y: number }; isEmpty(): boolean }): AcGeBox2d {
  const box = new AcGeBox2d()
  if (!extents || extents.isEmpty()) return box
  box.min.set(extents.min.x, extents.min.y)
  box.max.set(extents.max.x, extents.max.y)
  return box
}

function transformBounds(extents: AcGeBox2d, matrix: MatrixLike): AcGeBox2d {
  const result = new AcGeBox2d()
  if (!extents || extents.isEmpty()) return result
  const points = [
    [extents.min.x, extents.min.y],
    [extents.min.x, extents.max.y],
    [extents.max.x, extents.min.y],
    [extents.max.x, extents.max.y]
  ]
  for (const [x, y] of points) {
    const e = matrix.elements ?? []
    const tx = Number(e[0] ?? 1) * x + Number(e[4] ?? 0) * y + Number(e[12] ?? 0)
    const ty = Number(e[1] ?? 0) * x + Number(e[5] ?? 1) * y + Number(e[13] ?? 0)
    result.expandByPoint({ x: tx, y: ty })
  }
  return result
}

interface AutomaticRegionCandidate {
  bounds: AcGeBox2d
  objectIds: AcDbObjectId[]
}

interface EntityGeometry {
  entity: AcDbEntity
  bounds: AcGeBox2d
  centerX: number
  centerY: number
  rootObjectId: AcDbObjectId
}

function resolveActiveLayoutName(database: AcDbDatabase): string | undefined {
  const modelSpaceId = database.tables.blockTable.modelSpace.objectId
  if (database.currentSpaceId === modelSpaceId) return "Model"
  for (const layout of database.objects.layout.newIterator()) {
    if (layout.blockTableRecordId === database.currentSpaceId) {
      return layout.layoutName
    }
  }
  return undefined
}

function getActiveLayoutBlock(database: AcDbDatabase) {
  return database.tables.blockTable.getIdAt(database.currentSpaceId)
}

async function detectAutomaticRegionCandidates(
  database: AcDbDatabase,
  strategy: AutomaticRegionStrategy
): Promise<AutomaticRegionCandidate[]> {
  if (strategy === 'native-structure-v3') {
    const candidates = await detectNativeStructureCandidates(database)
    if (candidates.length > 0) return candidates
    return detectAutomaticRegionCandidatesRecursive(database)
  }
  if (strategy === 'grid-legacy-v1') {
    return detectAutomaticRegionCandidatesLegacy(database)
  }

  return detectAutomaticRegionCandidatesRecursive(database)
}

interface ScoredStructureCandidate extends AutomaticRegionCandidate {
  score: number
  source: 'block' | 'closed-boundary'
}

async function detectNativeStructureCandidates(
  database: AcDbDatabase
): Promise<AutomaticRegionCandidate[]> {
  const snapshots = await collectCompositeSnapshotsAsync(database)
  const geometries = snapshots
    .map(snapshot => ({
      entity: snapshot.entity,
      bounds: snapshot.bounds,
      centerX: (snapshot.bounds.min.x + snapshot.bounds.max.x) / 2,
      centerY: (snapshot.bounds.min.y + snapshot.bounds.max.y) / 2,
      rootObjectId: snapshot.rootObjectId
    }))
    .filter(item => isUsableAutomaticGeometry(item.bounds))
  if (geometries.length < 10) return []

  const drawingBounds = boundsForGeometries(geometries)
  const drawingArea = Math.max(boxArea(drawingBounds), 1)
  const candidates: ScoredStructureCandidate[] = []
  const rootSpaces = getCompositeRootSpaces(database)

  for (const space of rootSpaces) {
    for (const entity of space.newIterator()) {
      if (!isBlockReferenceLike(entity) || isMarkupLayer(entity.layer)) continue
      const bounds = snapshotFromEntity(entity).bounds
      const candidate = scoreStructureCandidate(
        bounds,
        entity.objectId,
        'block',
        geometries,
        drawingArea
      )
      if (candidate) candidates.push(candidate)
    }
  }

  for (const snapshot of snapshots) {
    if (!isClosedBoundaryEntity(snapshot.entity)) continue
    const candidate = scoreStructureCandidate(
      snapshot.bounds,
      snapshot.rootObjectId,
      'closed-boundary',
      geometries,
      drawingArea
    )
    if (candidate) candidates.push(candidate)
  }

  return suppressOverlappingStructureCandidates(candidates)
    .sort(compareCandidatesByReadingOrder)
    .slice(0, 50)
    .map(({ bounds, objectIds }) => ({ bounds, objectIds }))
}

function scoreStructureCandidate(
  bounds: AcGeBox2d,
  rootObjectId: AcDbObjectId,
  source: ScoredStructureCandidate['source'],
  geometries: EntityGeometry[],
  drawingArea: number
): ScoredStructureCandidate | undefined {
  if (bounds.isEmpty()) return undefined
  const area = boxArea(bounds)
  const areaRatio = area / drawingArea
  const aspectRatio = candidateAspectRatio(bounds)
  if (areaRatio < 0.00035 || areaRatio > 0.45 || aspectRatio > 12) return undefined

  const inside = geometries.filter(geometry =>
    containsPoint(bounds, geometry.centerX, geometry.centerY)
  )
  if (inside.length < (source === 'block' ? 12 : 18)) return undefined

  const innerBounds = insetBounds(bounds, 0.04)
  const innerCount = geometries.filter(geometry =>
    containsPoint(innerBounds, geometry.centerX, geometry.centerY)
  ).length
  const outerBounds = expandBounds(bounds, 0.12)
  const nearbyOutsideCount = geometries.filter(geometry =>
    !containsPoint(bounds, geometry.centerX, geometry.centerY) &&
    containsPoint(outerBounds, geometry.centerX, geometry.centerY)
  ).length
  const edgeSupport = inside.length > 0
    ? Math.max(0, 1 - innerCount / inside.length)
    : 0
  const isolation = inside.length / Math.max(inside.length + nearbyOutsideCount, 1)
  const contentScore = Math.min(inside.length / 120, 1)
  const shapeScore = Math.max(0, 1 - Math.max(aspectRatio - 4, 0) / 8)
  const scaleScore = areaRatio < 0.002
    ? areaRatio / 0.002
    : areaRatio > 0.2
      ? Math.max(0, (0.45 - areaRatio) / 0.25)
      : 1
  const sourceScore = source === 'closed-boundary' ? 1 : 0.82
  const score =
    0.27 * sourceScore +
    0.24 * contentScore +
    0.19 * isolation +
    0.14 * shapeScore +
    0.10 * scaleScore +
    0.06 * edgeSupport

  if (score < 0.58) return undefined
  return {
    bounds,
    objectIds: [...new Set(inside.map(item => item.rootObjectId).concat(rootObjectId))],
    score,
    source
  }
}

function isClosedBoundaryEntity(entity: AcDbEntity): boolean {
  const type = entity.type.toLowerCase()
  if (!type.includes('polyline')) return false
  const record = entity as unknown as EntityRecord
  return record.closed === true ||
    record.isClosed === true ||
    record.isClosed === 1 ||
    record.closed === 1
}

function insetBounds(bounds: AcGeBox2d, ratio: number): AcGeBox2d {
  const width = bounds.max.x - bounds.min.x
  const height = bounds.max.y - bounds.min.y
  const insetX = width * ratio
  const insetY = height * ratio
  const result = new AcGeBox2d()
  if (width <= insetX * 2 || height <= insetY * 2) return result
  result.min.set(bounds.min.x + insetX, bounds.min.y + insetY)
  result.max.set(bounds.max.x - insetX, bounds.max.y - insetY)
  return result
}

function containsPoint(bounds: AcGeBox2d, x: number, y: number): boolean {
  return x >= bounds.min.x && x <= bounds.max.x &&
    y >= bounds.min.y && y <= bounds.max.y
}

function suppressOverlappingStructureCandidates(
  candidates: ScoredStructureCandidate[]
): ScoredStructureCandidate[] {
  const ranked = candidates.sort((left, right) => right.score - left.score)
  const accepted: ScoredStructureCandidate[] = []
  for (const candidate of ranked) {
    const duplicate = accepted.some(existing => {
      const intersection = intersectionArea(candidate.bounds, existing.bounds)
      const smallerArea = Math.max(
        Math.min(boxArea(candidate.bounds), boxArea(existing.bounds)),
        1e-9
      )
      const union = Math.max(
        boxArea(candidate.bounds) + boxArea(existing.bounds) - intersection,
        1e-9
      )
      return intersection / smallerArea > 0.88 || intersection / union > 0.72
    })
    if (!duplicate) accepted.push(candidate)
  }
  return accepted
}

function intersectionArea(left: AcGeBox2d, right: AcGeBox2d): number {
  const width = Math.max(
    Math.min(left.max.x, right.max.x) - Math.max(left.min.x, right.min.x),
    0
  )
  const height = Math.max(
    Math.min(left.max.y, right.max.y) - Math.max(left.min.y, right.min.y),
    0
  )
  return width * height
}

function compareCandidatesByReadingOrder(
  left: AutomaticRegionCandidate,
  right: AutomaticRegionCandidate
): number {
  const topDelta = right.bounds.max.y - left.bounds.max.y
  return Math.abs(topDelta) > 1e-9
    ? topDelta
    : left.bounds.min.x - right.bounds.min.x
}

async function detectAutomaticRegionCandidatesLegacy(
  database: AcDbDatabase
): Promise<AutomaticRegionCandidate[]> {
  return detectAutomaticRegionCandidatesRecursive(database, true)
}

async function detectAutomaticRegionCandidatesRecursive(
  database: AcDbDatabase,
  legacyCompatible = false
): Promise<AutomaticRegionCandidate[]> {
  const composite = isCompositeDatabase(database)
  const snapshots = composite
    ? await collectCompositeSnapshotsAsync(database)
    : await collectDirectSnapshotsAsync(database)
  const geometries = snapshots
    .map(snapshot => {
      const bounds = snapshot.bounds
      return {
        entity: snapshot.entity,
        bounds,
        centerX: (bounds.max.x + bounds.min.x) / 2,
        centerY: (bounds.max.y + bounds.min.y) / 2,
        rootObjectId: snapshot.rootObjectId
      }
    })
    .filter(item => isUsableAutomaticGeometry(item.bounds))

  if (geometries.length < 20) return []
  const drawingBounds = boundsForGeometries(geometries)
  const components = findOccupiedGridComponents(geometries, drawingBounds)
  const candidates = components.flatMap(component =>
    legacyCompatible
      ? splitComponentOnce(component, geometries)
      : recursivelySplitComponent(component, geometries)
  )

  return candidates
    .filter(candidate => isValidAutomaticCandidate(candidate, geometries, drawingBounds))
    .sort((left, right) => {
      const topDelta = right.bounds.max.y - left.bounds.max.y
      return Math.abs(topDelta) > 1e-9
        ? topDelta
        : left.bounds.min.x - right.bounds.min.x
    })
    .slice(0, 50)
}

async function collectDirectSnapshotsAsync(
  database: AcDbDatabase
): Promise<CompositeSnapshot[]> {
  const active = getActiveLayoutBlock(database)
  if (!active) return []
  const output: CompositeSnapshot[] = []
  let processed = 0
  for (const entity of active.newIterator()) {
    const snapshot = snapshotFromEntity(entity)
    if (!snapshot.bounds.isEmpty()) output.push(snapshot)
    processed += 1
    if (processed % 250 === 0) await yieldToBrowser()
  }
  return output
}

async function collectCompositeSnapshotsAsync(
  database: AcDbDatabase
): Promise<CompositeSnapshot[]> {
  await yieldToBrowser()
  return collectCompositeSnapshots(database)
}

function yieldToBrowser(): Promise<void> {
  return new Promise(resolve => setTimeout(resolve, 0))
}
function findOccupiedGridComponents(
  geometries: EntityGeometry[],
  drawingBounds: AcGeBox2d
): AutomaticRegionCandidate[] {
  const gridSize = 48
  const width = Math.max(drawingBounds.max.x - drawingBounds.min.x, 1)
  const height = Math.max(drawingBounds.max.y - drawingBounds.min.y, 1)
  const cells = new Map<string, EntityGeometry[]>()

  for (const geometry of geometries) {
    const column = clampIndex(
      Math.floor(((geometry.centerX - drawingBounds.min.x) / width) * gridSize),
      gridSize
    )
    const row = clampIndex(
      Math.floor(((geometry.centerY - drawingBounds.min.y) / height) * gridSize),
      gridSize
    )
    const key = `${column},${row}`
    const values = cells.get(key) ?? []
    values.push(geometry)
    cells.set(key, values)
  }

  const occupied = new Set(
    [...cells.entries()]
      .filter(([, values]) => values.length >= 2)
      .map(([key]) => key)
  )
  const visited = new Set<string>()
  const components: AutomaticRegionCandidate[] = []

  for (const key of occupied) {
    if (visited.has(key)) continue
    const queue = [key]
    visited.add(key)
    const componentKeys: string[] = []
    while (queue.length > 0) {
      const current = queue.shift()!
      componentKeys.push(current)
      const [column, row] = current.split(',').map(Number)
      for (const [nextColumn, nextRow] of [
        [column + 1, row],
        [column - 1, row],
        [column, row + 1],
        [column, row - 1]
      ]) {
        const nextKey = `${nextColumn},${nextRow}`
        if (occupied.has(nextKey) && !visited.has(nextKey)) {
          visited.add(nextKey)
          queue.push(nextKey)
        }
      }
    }
    const members = componentKeys.flatMap(componentKey => cells.get(componentKey) ?? [])
    if (members.length >= 20) components.push(candidateFromGeometries(members))
  }
  return components
}

function splitComponentOnce(
  component: AutomaticRegionCandidate,
  geometries: EntityGeometry[]
): AutomaticRegionCandidate[] {
  const ids = new Set(component.objectIds)
  const members = geometries.filter(item => ids.has(item.rootObjectId))
  if (members.length < 120) return [component]

  const medianWidth = median(members.map(item => item.bounds.max.x - item.bounds.min.x))
  const medianHeight = median(members.map(item => item.bounds.max.y - item.bounds.min.y))
  const split = findConservativeGap(members, medianWidth, medianHeight)
  if (!split) return [component]

  const sorted = [...members].sort((left, right) =>
    split.axis === 'x' ? left.centerX - right.centerX : left.centerY - right.centerY
  )
  const left = candidateFromGeometries(sorted.slice(0, split.index))
  const right = candidateFromGeometries(sorted.slice(split.index))
  if (!isReasonableSplit(left, right)) return [component]
  return [left, right]
}

function recursivelySplitComponent(
  component: AutomaticRegionCandidate,
  geometries: EntityGeometry[],
  depth = 0
): AutomaticRegionCandidate[] {
  const members = geometries.filter(item => component.objectIds.includes(item.rootObjectId))
  if (depth >= 8 || members.length < 14) return [component]

  const split = findStrongProjectionGap(members)
  if (!split) return [component]

  const sorted = [...members].sort((left, right) =>
    split.axis === 'x' ? left.centerX - right.centerX : left.centerY - right.centerY
  )
  const left = candidateFromGeometries(sorted.slice(0, split.index))
  const right = candidateFromGeometries(sorted.slice(split.index))
  if (!isReasonableRecursiveSplit(left, right, component)) return [component]

  return [
    ...recursivelySplitComponent(left, geometries, depth + 1),
    ...recursivelySplitComponent(right, geometries, depth + 1)
  ]
}

function findStrongProjectionGap(
  members: EntityGeometry[]
): { axis: 'x' | 'y'; index: number; score: number } | undefined {
  const candidates: Array<{ axis: 'x' | 'y'; index: number; score: number }> = []
  for (const axis of ['x', 'y'] as const) {
    const sorted = [...members].sort((left, right) =>
      axis === 'x' ? left.centerX - right.centerX : left.centerY - right.centerY
    )
    if (sorted.length < 14) continue

    const sizes = sorted.map(item => axis === 'x'
      ? item.bounds.max.x - item.bounds.min.x
      : item.bounds.max.y - item.bounds.min.y)
    const typicalSize = median(sizes)
    const first = sorted[0]
    const last = sorted[sorted.length - 1]
    const span = axis === 'x'
      ? last.centerX - first.centerX
      : last.centerY - first.centerY
    const minimumGap = Math.max(typicalSize * 1.5, span * 0.012, 1e-9)
    const minimumGroupSize = Math.max(6, Math.floor(sorted.length * 0.08))

    for (
      let index = minimumGroupSize;
      index <= sorted.length - minimumGroupSize;
      index += 1
    ) {
      const previous = sorted[index - 1]
      const current = sorted[index]
      const previousMax = axis === 'x' ? previous.bounds.max.x : previous.bounds.max.y
      const currentMin = axis === 'x' ? current.bounds.min.x : current.bounds.min.y
      const emptyGap = currentMin - previousMax
      const centerGap = (axis === 'x' ? current.centerX : current.centerY) -
        (axis === 'x' ? previous.centerX : previous.centerY)
      const gap = Math.max(emptyGap, centerGap * 0.35)
      if (gap >= minimumGap) {
        candidates.push({ axis, index, score: gap / minimumGap })
      }
    }
  }
  candidates.sort((left, right) => right.score - left.score)
  return candidates[0]
}

function isReasonableRecursiveSplit(
  left: AutomaticRegionCandidate,
  right: AutomaticRegionCandidate,
  parent: AutomaticRegionCandidate
): boolean {
  if (left.objectIds.length < 6 || right.objectIds.length < 6) return false
  if (candidateAspectRatio(left.bounds) > 14 || candidateAspectRatio(right.bounds) > 14) {
    return false
  }
  const parentArea = Math.max(boxArea(parent.bounds), 1e-9)
  const childArea = boxArea(left.bounds) + boxArea(right.bounds)
  return childArea <= parentArea * 1.15
}

function findConservativeGap(
  members: EntityGeometry[],
  medianWidth: number,
  medianHeight: number
): { axis: 'x' | 'y'; index: number; score: number } | undefined {
  const candidates: Array<{ axis: 'x' | 'y'; index: number; score: number }> = []
  for (const axis of ['x', 'y'] as const) {
    const sorted = [...members].sort((left, right) =>
      axis === 'x' ? left.centerX - right.centerX : left.centerY - right.centerY
    )
    const typicalSize = axis === 'x' ? medianWidth : medianHeight
    const axisSpan = axis === 'x'
      ? sorted[sorted.length - 1].centerX - sorted[0].centerX
      : sorted[sorted.length - 1].centerY - sorted[0].centerY
    const threshold = Math.max(typicalSize * 10, axisSpan * 0.025, 1e-9)
    for (let index = 80; index < sorted.length - 80; index += 1) {
      const previous = sorted[index - 1]
      const current = sorted[index]
      const previousCenter = axis === 'x' ? previous.centerX : previous.centerY
      const currentCenter = axis === 'x' ? current.centerX : current.centerY
      const gap = currentCenter - previousCenter
      if (gap >= threshold) {
        candidates.push({ axis, index, score: gap / threshold })
      }
    }
  }
  candidates.sort((left, right) => right.score - left.score)
  return candidates[0]
}

function candidateFromGeometries(
  members: EntityGeometry[]
): AutomaticRegionCandidate {
  return {
    bounds: boundsForGeometries(members),
    objectIds: [...new Set(members.map(item => item.rootObjectId))]
  }
}

function clampIndex(value: number, size: number): number {
  return Math.max(0, Math.min(size - 1, value))
}
function isUsableAutomaticGeometry(bounds: AcGeBox2d): boolean {
  if (bounds.isEmpty()) return false
  const width = bounds.max.x - bounds.min.x
  const height = bounds.max.y - bounds.min.y
  const epsilon = 1e-9
  return (
    Number.isFinite(width) &&
    Number.isFinite(height) &&
    width >= -epsilon &&
    height >= -epsilon &&
    Math.max(width, height) > epsilon
  )
}

function isReasonableSplit(
  left: AutomaticRegionCandidate,
  right: AutomaticRegionCandidate
): boolean {
  return candidateAspectRatio(left.bounds) <= 20 && candidateAspectRatio(right.bounds) <= 20
}

function isValidAutomaticCandidate(
  candidate: AutomaticRegionCandidate,
  geometries: EntityGeometry[],
  drawingBounds: AcGeBox2d
): boolean {
  const members = geometries.filter(item => candidate.objectIds.includes(item.rootObjectId))
  if (members.length < 20 || !isUsableAutomaticGeometry(candidate.bounds)) return false
  if (candidateAspectRatio(candidate.bounds) > 20) return false
  const width = candidate.bounds.max.x - candidate.bounds.min.x
  const height = candidate.bounds.max.y - candidate.bounds.min.y
  const drawingWidth = Math.max(drawingBounds.max.x - drawingBounds.min.x, 1)
  const drawingHeight = Math.max(drawingBounds.max.y - drawingBounds.min.y, 1)
  return width < drawingWidth * 0.92 && height < drawingHeight * 0.92
}

function candidateAspectRatio(bounds: AcGeBox2d): number {
  const width = Math.max(bounds.max.x - bounds.min.x, 1e-9)
  const height = Math.max(bounds.max.y - bounds.min.y, 1e-9)
  return Math.max(width / height, height / width)
}

function median(values: number[]): number {
  const sorted = values
    .filter(value => Number.isFinite(value) && value > 1e-9)
    .sort((left, right) => left - right)
  if (sorted.length === 0) return 1
  const middle = Math.floor(sorted.length / 2)
  return sorted.length % 2 === 0
    ? (sorted[middle - 1] + sorted[middle]) / 2
    : sorted[middle]
}
function boundsForGeometries(geometries: EntityGeometry[]): AcGeBox2d {
  const bounds = new AcGeBox2d()
  geometries.forEach(item => {
    bounds.expandByPoint(item.bounds.min)
    bounds.expandByPoint(item.bounds.max)
  })
  return bounds
}

function boxArea(bounds: AcGeBox2d): number {
  return Math.max(bounds.max.x - bounds.min.x, 0) *
    Math.max(bounds.max.y - bounds.min.y, 0)
}

function calculateEntityBounds(entities: AcDbEntity[]): AcGeBox2d {
  const bounds = new AcGeBox2d()
  for (const entity of entities) {
    const extents = entity.geometricExtents
    if (!extents || extents.isEmpty()) continue
    bounds.expandByPoint(extents.min)
    bounds.expandByPoint(extents.max)
  }
  return bounds
}

function expandBounds(bounds: AcGeBox2d, ratio: number): AcGeBox2d {
  const width = Math.max(bounds.max.x - bounds.min.x, 1)
  const height = Math.max(bounds.max.y - bounds.min.y, 1)
  const paddingX = width * Math.max(ratio, 0)
  const paddingY = height * Math.max(ratio, 0)
  const expanded = new AcGeBox2d()
  expanded.min.set(bounds.min.x - paddingX, bounds.min.y - paddingY)
  expanded.max.set(bounds.max.x + paddingX, bounds.max.y + paddingY)
  return expanded
}

function collectRegionObjectIds(
  view: AcTrView2d,
  bounds: AcGeBox2d
): AcDbObjectId[] {
  const ids = new Set<AcDbObjectId>()
  for (const item of view.search(bounds, { selectionMode: 'crossing' })) {
    if (item.id) ids.add(item.id)
  }
  return [...ids]
}

function summarizeEntity(entity: AcDbEntity): CadRegionEntitySummary {
  const record = entity as unknown as EntityRecord
  const summary: CadRegionEntitySummary = {
    objectId: String(entity.objectId),
    type: resolveEntityType(entity),
    layer: entity.layer ?? ''
  }
  const extents = entity.geometricExtents
  if (extents && !extents.isEmpty()) {
    summary.bounds = {
      min: serializePoint(extents.min),
      max: serializePoint(extents.max)
    }
  }

  const text = firstString(record, ['text', 'contents', 'content', 'value'])
  if (text) summary.text = text

  const blockName = firstString(record, [
    'blockName',
    'blockTableRecordName',
    'name'
  ])
  if (blockName && summary.type.toLowerCase().includes('block')) {
    summary.blockName = blockName
  }

  const position = firstPoint(record, [
    'position',
    'insertPoint',
    'insertionPoint',
    'insert',
    'origin'
  ])
  if (position) summary.position = position

  const rotation = firstNumber(record, ['rotation', 'rotationAngle'])
  if (rotation !== undefined) summary.rotation = rotation

  const attributes = extractAttributes(record)
  if (Object.keys(attributes).length > 0) summary.attributes = attributes

  return summary
}

function resolveEntityType(entity: AcDbEntity): string {
  const constructor = entity.constructor as { typeName?: string; name?: string }
  return constructor.typeName ?? constructor.name ?? 'AcDbEntity'
}

function firstString(
  record: EntityRecord | undefined,
  keys: string[]
): string | undefined {
  if (!record) return undefined
  for (const key of keys) {
    const value = record[key]
    if (typeof value === 'string' && value.trim()) return value.trim()
  }
  return undefined
}

function firstNumber(record: EntityRecord, keys: string[]): number | undefined {
  for (const key of keys) {
    const value = record[key]
    if (typeof value === 'number' && Number.isFinite(value)) return value
  }
  return undefined
}

function firstPoint(
  record: EntityRecord,
  keys: string[]
): CadRegionPoint | undefined {
  for (const key of keys) {
    const point = toPoint(record[key])
    if (point) return point
  }
  return undefined
}

function toPoint(value: unknown): CadRegionPoint | undefined {
  if (!value || typeof value !== 'object') return undefined
  const point = value as Partial<AcGePoint3dLike>
  if (typeof point.x !== 'number' || typeof point.y !== 'number') {
    return undefined
  }
  return serializePoint(point as AcGePoint2dLike)
}

function extractAttributes(record: EntityRecord): Record<string, string> {
  const output: Record<string, string> = {}
  const rawAttributes = record.attributes ?? record.attribs
  if (!Array.isArray(rawAttributes)) return output

  for (const rawAttribute of rawAttributes) {
    if (!rawAttribute || typeof rawAttribute !== 'object') continue
    const attribute = rawAttribute as EntityRecord
    const tag = firstString(attribute, ['tag', 'name', 'key'])
    const value = firstString(attribute, ['text', 'value', 'content'])
    if (tag && value) output[tag] = value
  }
  return output
}

function captureRegionImage(bounds: AcGeBox2d, longSide: number): string {
  const dataUrl = new AcApPngConvertor().toDataURL(bounds, longSide)
  if (!dataUrl) {
    throw new Error('CAD 离屏渲染器尚未准备完成。')
  }
  return dataUrl
}

function resolveImageMetadata(
  bounds: AcGeBox2d,
  contextEntityCount: number
): CadRegionImageMetadata {
  const longSide = resolveExportLongSide(contextEntityCount)
  const width = Math.max(bounds.max.x - bounds.min.x, Number.EPSILON)
  const height = Math.max(bounds.max.y - bounds.min.y, Number.EPSILON)
  const aspect = width / height
  const output =
    aspect >= 1
      ? { width: longSide, height: Math.max(1, Math.round(longSide / aspect)) }
      : { width: Math.max(1, Math.round(longSide * aspect)), height: longSide }
  return {
    resolutionStrategy: 'linear-entity-count-v1',
    contextEntityCount,
    longSide,
    ...output
  }
}

function resolveExportLongSide(contextEntityCount: number): number {
  const safeCount = Math.max(contextEntityCount, 0)
  const pixelsPerEntity =
    (REFERENCE_EXPORT_LONG_SIDE - MIN_EXPORT_LONG_SIDE) /
    REFERENCE_ENTITY_COUNT
  const requested = MIN_EXPORT_LONG_SIDE + safeCount * pixelsPerEntity
  const bounded = Math.min(
    MAX_EXPORT_LONG_SIDE,
    Math.max(MIN_EXPORT_LONG_SIDE, requested)
  )
  return Math.round(bounded / EXPORT_SIZE_STEP) * EXPORT_SIZE_STEP
}

function createRunId(): string {
  const timestamp = new Date().toISOString().replace(/[-:.]/g, "").replace(/Z$/, "Z")
  const random = Math.random().toString(36).slice(2, 8)
  return `run_${timestamp}_${random}`
}

function createRegionId(): string {
  const timestamp = Date.now().toString(36)
  const random = Math.random().toString(36).slice(2, 8)
  return `region_${timestamp}_${random}`
}

function serializeBounds(bounds: AcGeBox2d): CadRegionBounds {
  return {
    min: serializePoint(bounds.min),
    max: serializePoint(bounds.max)
  }
}

function serializePoint(point: AcGePoint2dLike): CadRegionPoint {
  return {
    x: Number(point.x),
    y: Number(point.y)
  }
}
async function submitRegion(
  endpoint: string,
  payload: CadRegionPayload
): Promise<CadRegionAnalysisResponse> {
  const response = await fetch(endpoint, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  })
  const responseBody = (await response.json()) as
    | CadRegionAnalysisResponse
    | { error?: string }
  if (!response.ok) {
    throw new Error('error' in responseBody ? responseBody.error : response.statusText)
  }
  return responseBody as CadRegionAnalysisResponse
}


export const CAD_REGION_SELECT_ICON = `
<svg viewBox="0 0 24 24" aria-hidden="true">
  <path fill="none" stroke="currentColor" stroke-width="1.8" d="M5 5h14v14H5z"/>
  <path fill="currentColor" d="M3 3h5v1.8H4.8V8H3V3Zm13 0h5v5h-1.8V4.8H16V3ZM3 16h1.8v3.2H8V21H3v-5Zm16.2 0H21v5h-5v-1.8h3.2V16Z"/>
</svg>`

export const CAD_REGION_MULTI_SELECT_ICON = `
<svg viewBox="0 0 24 24" aria-hidden="true">
  <path fill="none" stroke="currentColor" stroke-width="1.6" d="M3.5 5.5h9v9h-9zM11.5 9.5h9v9h-9z"/>
  <path fill="currentColor" d="M7.1 3H9v5.1H7.1V3Zm0 12.9H9V21H7.1v-5.1ZM3 7.1h5.1V9H3V7.1Zm12.9 0H21V9h-5.1V7.1Z"/>
</svg>`

export const CAD_REGION_AUTO_SCAN_ICON = `
<svg viewBox="0 0 24 24" aria-hidden="true">
  <path fill="none" stroke="currentColor" stroke-width="1.8" d="M4 4h5M4 4v5M20 4h-5M20 4v5M4 20h5M4 20v-5M20 20h-5M20 20v-5"/>
  <path fill="currentColor" d="m12.8 5.2 1.1 3.1 3.1 1.1-3.1 1.1-1.1 3.1-1.1-3.1-3.1-1.1 3.1-1.1 1.1-3.1Z"/>
  <path fill="none" stroke="currentColor" stroke-width="1.6" d="M7 16h10M7 18.5h7"/>
</svg>`

export const CAD_BACKGROUND_ICON = `
<svg viewBox="0 0 24 24" aria-hidden="true">
  <path fill="currentColor" d="M12 3a9 9 0 1 0 9 9h-9V3Z"/>
  <path fill="none" stroke="currentColor" stroke-width="1.8" d="M14 3.3A9 9 0 0 1 20.7 10H14V3.3Z"/>
  <path fill="none" stroke="currentColor" stroke-width="1.5" d="M5.7 16.5h3.1M7.2 15v3M15.2 16.5h3.1M16.7 15v3"/>
</svg>`
