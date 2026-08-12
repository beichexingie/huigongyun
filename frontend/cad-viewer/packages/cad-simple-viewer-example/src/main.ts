import {
  type AcApSimpleUiPlugin,
  type AcExDockPanelSide,
  type AcExToolbarPlacement,
  SIMPLE_UI_PLUGIN_NAME,
  toolbarPreset
} from '@mlightcad/cad-simple-ui-plugin'
import { registerSimpleUiPlugin } from '@mlightcad/cad-simple-ui-plugin/register'
import {
  AcApDocManager,
  AcApOpenDatabaseOptions,
  AcApQNewCmd,
  AcApSettingManager,
  type AcTrView2d,
  AcEdOpenMode,
  applyUiTheme,
  isCompactUiLayout,
  LIBREDWG_PARSER_WORKER_FILE,
  MTEXT_RENDERER_WORKER_FILE
} from '@mlightcad/cad-simple-viewer'
import {
  AcDbDatabase,
  AcDbSystemVariables,
  AcDbSysVarManager,
  acdbHostApplicationServices,
  log
} from '@mlightcad/data-model'

import { injectAppShellResponsiveStyles } from './appShellResponsiveStyles'
import {
  CAD_BACKGROUND_ICON,
  CAD_REGION_AUTO_SCAN_ICON,
  CAD_REGION_MULTI_SELECT_ICON,
  CAD_REGION_SELECT_ICON,
  CadRegionAnalysisController
} from './cadRegionAnalysis'
import { createDemoDockTabPanel } from './demoDockTabPanel'
import {
  applyDemoToolbarLayout,
  DEMO_TOOLBAR_LAYOUTS,
  getCurrentDemoToolbarLayoutId
} from './demoToolbarPresets'
import { setupFileSidebarResize } from './fileSidebarResize'
import { registerLazyPlugins } from './register'

const EXAMPLE_COMMAND_ALIASES = {
  LINE: ['LX'],
  CIRCLE: ['CI'],
  ZOOM: ['ZZ']
}

/** Query-gated open-file profiling (`?openprof=1`). */
function isOpenProfMode(): boolean {
  return new URLSearchParams(window.location.search).has('openprof')
}

/**
 * OPENPROF runs use main-thread MTEXT by default (skip worker transfer cost).
 * Pass `worker=1` to measure the worker MTEXT path instead.
 */
function isWorkerOpenMode(): boolean {
  return new URLSearchParams(window.location.search).has('worker')
}

function installOpenProfConsoleCapture(): void {
  const w = window as Window & {
    __OPENPROF_REPORT__?: string
    __OPENPROF_DONE__?: boolean
  }
  w.__OPENPROF_DONE__ = false
  const originalLog = console.log.bind(console)
  console.log = (...args: unknown[]) => {
    originalLog(...args)
    const text = args
      .map(arg => (typeof arg === 'string' ? arg : String(arg)))
      .join(' ')
    if (text.includes('OPENPROF (open-file profile)')) {
      w.__OPENPROF_REPORT__ = text
      w.__OPENPROF_DONE__ = true
    }
  }
}

class CadViewerApp {
  private container: HTMLDivElement
  private fileInput: HTMLInputElement
  private centerOpenButton: HTMLButtonElement
  private viewerPane: HTMLElement
  private emptyState: HTMLDivElement
  private predefinedButtons: NodeListOf<HTMLButtonElement>
  private fileSidebarColumn: HTMLElement
  private fileSidebar: HTMLElement
  private fileSidebarBody: HTMLElement
  private fileSidebarToggle: HTMLButtonElement
  private fileSidebarSubtitle: HTMLSpanElement
  private displayButton: HTMLButtonElement
  private displayMenu: HTMLDivElement
  private displayLineWeightCheckbox: HTMLInputElement
  private displayCommandLineCheckbox: HTMLInputElement
  private displaySidebarCheckbox: HTMLInputElement
  private dockButton: HTMLButtonElement
  private dockMenu: HTMLDivElement
  private dockOpenToggle: HTMLButtonElement
  private dockAddTabButton: HTMLButtonElement
  private dockSizeInput: HTMLInputElement
  private dockSizeLabel: HTMLSpanElement
  private toolbarLayoutSelect: HTMLSelectElement
  private viewerToolbarButton: HTMLButtonElement
  private viewerToolbarMenu: HTMLDivElement
  private viewerToolbarVisibilityToggle: HTMLButtonElement
  private viewerToolbarCollapseToggle: HTMLButtonElement
  private viewerToolbarEdgeOffsetInput: HTMLInputElement
  private viewerToolbarPlacementButtons: NodeListOf<HTMLButtonElement>
  private devToolbar: HTMLElement
  private devNewButton: HTMLButtonElement
  private displayMenuOpen = false
  private dockMenuOpen = false
  private demoDockTabCount = 0
  private viewerToolbarMenuOpen = false
  private isInitialized = false
  private hasOpenedFile = false
  private isLoadingFile = false
  private cadRegionAnalysis?: CadRegionAnalysisController
  private highContrastDisplay = false
  private currentProject = ''
  private currentRunId = ''
  private projectSelect: HTMLSelectElement
  private projectSelector: HTMLElement

  constructor() {
    this.container = document.getElementById('cad-container') as HTMLDivElement
    this.fileInput = document.getElementById(
      'fileInputElement'
    ) as HTMLInputElement
    this.centerOpenButton = document.getElementById(
      'centerOpenButton'
    ) as HTMLButtonElement
    this.viewerPane = document.getElementById('viewerPane') as HTMLElement
    this.emptyState = document.getElementById('emptyState') as HTMLDivElement
    this.predefinedButtons = document.querySelectorAll(
      '#predefinedFileList .file-list-item'
    ) as NodeListOf<HTMLButtonElement>
    this.fileSidebarColumn = document.getElementById(
      'fileSidebarColumn'
    ) as HTMLElement
    this.fileSidebar = document.getElementById('fileSidebar') as HTMLElement
    this.fileSidebarBody = document.getElementById(
      'fileSidebarBody'
    ) as HTMLElement
    this.fileSidebarToggle = document.getElementById(
      'fileSidebarToggle'
    ) as HTMLButtonElement
    this.fileSidebarSubtitle = document.getElementById(
      'fileSidebarSubtitle'
    ) as HTMLSpanElement
    this.displayButton = document.getElementById(
      'devDisplayButton'
    ) as HTMLButtonElement
    this.displayMenu = document.getElementById(
      'devDisplayMenu'
    ) as HTMLDivElement
    this.displayLineWeightCheckbox = document.getElementById(
      'devDisplayLineWeight'
    ) as HTMLInputElement
    this.displayCommandLineCheckbox = document.getElementById(
      'devDisplayCommandLine'
    ) as HTMLInputElement
    this.displaySidebarCheckbox = document.getElementById(
      'devDisplaySidebar'
    ) as HTMLInputElement
    this.dockButton = document.getElementById(
      'devDockButton'
    ) as HTMLButtonElement
    this.dockMenu = document.getElementById('devDockMenu') as HTMLDivElement
    this.dockOpenToggle = document.getElementById(
      'devDockOpenToggle'
    ) as HTMLButtonElement
    this.dockAddTabButton = document.getElementById(
      'devDockAddTab'
    ) as HTMLButtonElement
    this.dockSizeInput = document.getElementById(
      'devDockSizeInput'
    ) as HTMLInputElement
    this.dockSizeLabel = document.getElementById(
      'devDockSizeLabel'
    ) as HTMLSpanElement
    this.toolbarLayoutSelect = document.getElementById(
      'devToolbarLayoutSelect'
    ) as HTMLSelectElement
    this.viewerToolbarButton = document.getElementById(
      'devViewerToolbarButton'
    ) as HTMLButtonElement
    this.viewerToolbarMenu = document.getElementById(
      'devViewerToolbarMenu'
    ) as HTMLDivElement
    this.viewerToolbarVisibilityToggle = document.getElementById(
      'devViewerToolbarVisibilityToggle'
    ) as HTMLButtonElement
    this.viewerToolbarCollapseToggle = document.getElementById(
      'devViewerToolbarCollapseToggle'
    ) as HTMLButtonElement
    this.viewerToolbarEdgeOffsetInput = document.getElementById(
      'devViewerToolbarEdgeOffset'
    ) as HTMLInputElement
    this.viewerToolbarPlacementButtons = document.querySelectorAll(
      '[data-viewer-toolbar-placement]'
    ) as NodeListOf<HTMLButtonElement>
    this.devToolbar = document.getElementById('devToolbar') as HTMLElement
    this.devNewButton = document.getElementById(
      'devNewButton'
    ) as HTMLButtonElement
    this.projectSelect = document.getElementById('projectSelect') as HTMLSelectElement
    this.projectSelector = document.getElementById('projectSelector') as HTMLElement

    this.projectSelect.addEventListener('change', () => {
      this.currentProject = this.projectSelect.value.trim()
      localStorage.setItem('huigongyun.currentProject', this.currentProject)
      this.cadRegionAnalysis?.setProject(this.currentProject)
      this.showMessage(
        this.currentProject ? `\u5df2\u5207\u6362\u5230\u9879\u76ee\uff1a${this.currentProject}` : '\u8bf7\u9009\u62e9\u9879\u76ee',
        'info'
      )
    })
    void this.loadProjects()

    this.setupFileHandling()
    this.setupPredefinedFileActions()
    this.setupMobileSidebar()
    const fileSidebarResizeHandle = document.getElementById(
      'fileSidebarResizeHandle'
    )
    if (fileSidebarResizeHandle) {
      setupFileSidebarResize(this.fileSidebarColumn, fileSidebarResizeHandle)
    }
    this.setupDevToolbar()
    this.setupDisplayMenu()
    this.setupDockMenu()
    this.setupViewerToolbarMenu()
    this.updateEmptyStateVisibility()
  }

  private setupDisplayMenu() {
    this.displayButton.addEventListener('click', event => {
      event.stopPropagation()
      void this.toggleDisplayMenu()
    })

    this.displayLineWeightCheckbox.addEventListener('click', event => {
      event.stopPropagation()
    })
    this.displayLineWeightCheckbox.addEventListener('change', event => {
      event.stopPropagation()
      void this.applyLineWeightDisplay(this.displayLineWeightCheckbox.checked)
    })

    this.displayCommandLineCheckbox.addEventListener('click', event => {
      event.stopPropagation()
    })
    this.displayCommandLineCheckbox.addEventListener('change', event => {
      event.stopPropagation()
      void this.applyCommandLineDisplay(this.displayCommandLineCheckbox.checked)
    })

    this.displaySidebarCheckbox.addEventListener('click', event => {
      event.stopPropagation()
    })
    this.displaySidebarCheckbox.addEventListener('change', event => {
      event.stopPropagation()
      this.applySidebarDisplay(this.displaySidebarCheckbox.checked)
    })

    AcApSettingManager.instance.events.modified.addEventListener(args => {
      if (args.key !== 'isShowCommandLine' || !this.displayMenuOpen) return
      this.syncDisplayMenuState()
    })

    document.addEventListener('pointerdown', event => {
      if (!this.displayMenuOpen) return
      if (!(event.target instanceof Node)) return
      if (
        this.displayMenu.contains(event.target) ||
        this.displayButton.contains(event.target)
      ) {
        return
      }
      this.closeDisplayMenu()
    })
  }

  private async toggleDisplayMenu() {
    if (this.displayMenuOpen) {
      this.closeDisplayMenu()
      return
    }
    this.closeDockMenu()
    this.closeViewerToolbarMenu()
    await this.initialize()
    if (!this.isDevToolbarEnabled()) return
    this.openDisplayMenu()
  }

  private openDisplayMenu() {
    this.syncDisplayMenuState()
    this.displayMenu.hidden = false
    this.displayMenuOpen = true
    this.displayButton.setAttribute('aria-expanded', 'true')
  }

  private closeDisplayMenu() {
    this.displayMenu.hidden = true
    this.displayMenuOpen = false
    this.displayButton.setAttribute('aria-expanded', 'false')
  }

  private async applyLineWeightDisplay(enabled: boolean) {
    await this.initialize()

    const doc = AcApDocManager.instance.curDocument
    if (!doc) {
      this.syncDisplayMenuState()
      this.showMessage('Open a drawing first to toggle line weight', 'info')
      return
    }

    AcDbSysVarManager.instance().setVar(
      'LWDISPLAY',
      enabled ? 1 : 0,
      doc.database
    )
    this.syncDisplayMenuState()
    this.showMessage(
      `Line weight display ${enabled ? 'enabled' : 'disabled'}`,
      'success'
    )
  }

  private async applyCommandLineDisplay(visible: boolean) {
    await this.initialize()

    AcApSettingManager.instance.isShowCommandLine = visible
    this.syncDisplayMenuState()
    this.showMessage(
      visible ? 'Command line shown' : 'Command line hidden',
      'success'
    )
  }

  private applySidebarDisplay(visible: boolean) {
    this.fileSidebarColumn.classList.toggle('is-hidden', !visible)
    this.syncDisplayMenuState()
    this.showMessage(visible ? 'Sidebar shown' : 'Sidebar hidden', 'success')
  }

  private isFileSidebarVisible(): boolean {
    return !this.fileSidebarColumn.classList.contains('is-hidden')
  }

  private syncDisplayMenuState() {
    const enabled = this.isDevToolbarEnabled()
    const lineWeightOn = enabled && this.isLineWeightEnabled()
    const commandLineOn = AcApSettingManager.instance.isShowCommandLine
    const sidebarOn = this.isFileSidebarVisible()

    this.displayButton.disabled = !enabled
    this.displayLineWeightCheckbox.disabled = !enabled
    this.displayCommandLineCheckbox.disabled = !enabled
    this.displaySidebarCheckbox.disabled = !enabled
    this.displayLineWeightCheckbox.checked = lineWeightOn
    this.displayCommandLineCheckbox.checked = commandLineOn
    this.displaySidebarCheckbox.checked = sidebarOn
    this.displayButton.textContent = 'Display'
  }

  private setupDockMenu() {
    this.dockButton.addEventListener('click', event => {
      event.stopPropagation()
      void this.toggleDockMenu()
    })

    this.dockOpenToggle.addEventListener('click', event => {
      event.stopPropagation()
      void this.toggleDockPanelOpen()
    })

    this.dockAddTabButton.addEventListener('click', event => {
      event.stopPropagation()
      void this.addDemoDockTab()
    })

    this.dockSizeInput.addEventListener('change', () => {
      void this.applyDockPanelSize()
    })

    document.addEventListener('pointerdown', event => {
      if (!this.dockMenuOpen) return
      if (!(event.target instanceof Node)) return
      if (
        this.dockMenu.contains(event.target) ||
        this.dockButton.contains(event.target)
      ) {
        return
      }
      this.closeDockMenu()
    })
  }

  private async toggleDockMenu() {
    if (this.dockMenuOpen) {
      this.closeDockMenu()
      return
    }
    this.closeViewerToolbarMenu()
    this.closeDisplayMenu()
    await this.initialize()
    if (!this.isDevToolbarEnabled()) return
    this.openDockMenu()
  }

  private openDockMenu() {
    this.syncDockMenuState()
    this.dockMenu.hidden = false
    this.dockMenuOpen = true
    this.dockButton.setAttribute('aria-expanded', 'true')
  }

  private closeDockMenu() {
    this.dockMenu.hidden = true
    this.dockMenuOpen = false
    this.dockButton.setAttribute('aria-expanded', 'false')
  }

  private isDockSizeVertical(side: AcExDockPanelSide | undefined): boolean {
    return side === 'top' || side === 'bottom'
  }

  private async toggleDockPanelOpen() {
    await this.initialize()

    const plugin = this.getSimpleUiPlugin()
    if (!plugin) {
      this.showMessage('Simple UI plugin is not loaded', 'error')
      return
    }

    const nextOpen = !plugin.isDockPanelOpen()
    if (nextOpen) {
      if (!plugin.setDockPanelOpen(true)) {
        this.showMessage('Dock panel is not available', 'error')
        return
      }
    } else if (!plugin.setDockPanelOpen(false)) {
      this.showMessage('Dock panel is not available', 'error')
      return
    }

    this.syncDockMenuState()
    this.showMessage(
      nextOpen ? 'Dock panel opened' : 'Dock panel closed',
      'success'
    )
  }

  private async addDemoDockTab() {
    await this.initialize()

    const plugin = this.getSimpleUiPlugin()
    if (!plugin) {
      this.showMessage('Simple UI plugin is not loaded', 'error')
      return
    }

    this.demoDockTabCount += 1
    const tabNumber = this.demoDockTabCount
    const tabId = `demo-${tabNumber}`

    const added = plugin.addDockPanelTab({
      id: tabId,
      label: `Demo ${tabNumber}`,
      content: createDemoDockTabPanel(tabNumber)
    })

    if (!added) {
      this.demoDockTabCount -= 1
      this.showMessage('Failed to add dock tab', 'error')
      return
    }

    this.syncDockMenuState()
    this.showMessage(`Added dock tab: Demo ${tabNumber}`, 'success')
  }

  private async applyDockPanelSize() {
    await this.initialize()

    const plugin = this.getSimpleUiPlugin()
    if (!plugin) {
      this.showMessage('Simple UI plugin is not loaded', 'error')
      return
    }

    const size = Number.parseInt(this.dockSizeInput.value, 10)
    if (!Number.isFinite(size) || size < 120) {
      this.syncDockMenuState()
      this.showMessage('Dock size must be at least 120px', 'error')
      return
    }

    if (!plugin.setDockPanelSize(size)) {
      this.showMessage('Dock panel is not available', 'error')
      return
    }

    this.syncDockMenuState()
    const side = plugin.getDockPanelSide()
    const dimension = this.isDockSizeVertical(side) ? 'height' : 'width'
    this.showMessage(`Dock ${dimension}: ${size}px`, 'success')
  }

  private syncDockMenuState() {
    const plugin = this.getSimpleUiPlugin()
    const enabled = this.isDevToolbarEnabled() && Boolean(plugin)
    const isOpen = plugin?.isDockPanelOpen() ?? false
    const side = plugin?.getDockPanelSide()
    const size =
      plugin?.getDockPanelSize() ?? (this.isDockSizeVertical(side) ? 240 : 280)

    this.dockButton.disabled = !enabled
    this.dockOpenToggle.disabled = !enabled
    this.dockAddTabButton.disabled = !enabled
    this.dockOpenToggle.textContent = isOpen ? 'Close Dock' : 'Open Dock'
    this.dockSizeInput.disabled = !enabled
    this.dockSizeInput.value = String(size)
    this.dockSizeLabel.textContent = this.isDockSizeVertical(side)
      ? 'Height (px)'
      : 'Width (px)'
    this.dockButton.textContent = 'Dock'
  }

  private setupViewerToolbarMenu() {
    this.toolbarLayoutSelect.innerHTML = ''
    for (const layout of DEMO_TOOLBAR_LAYOUTS) {
      const option = document.createElement('option')
      option.value = layout.id
      option.textContent = layout.label
      this.toolbarLayoutSelect.appendChild(option)
    }

    this.toolbarLayoutSelect.addEventListener('click', event => {
      event.stopPropagation()
    })
    this.toolbarLayoutSelect.addEventListener('change', event => {
      event.stopPropagation()
      void this.applyToolbarLayout(this.toolbarLayoutSelect.value)
    })

    this.viewerToolbarButton.addEventListener('click', event => {
      event.stopPropagation()
      void this.toggleViewerToolbarMenu()
    })

    this.viewerToolbarPlacementButtons.forEach(button => {
      button.addEventListener('click', event => {
        event.stopPropagation()
        const placement = button.dataset.viewerToolbarPlacement as
          | AcExToolbarPlacement
          | undefined
        if (!placement) return
        void this.applyViewerToolbarPlacement(placement)
      })
    })

    this.viewerToolbarVisibilityToggle.addEventListener('click', event => {
      event.stopPropagation()
      void this.toggleViewerToolbarVisibility()
    })

    this.viewerToolbarCollapseToggle.addEventListener('click', event => {
      event.stopPropagation()
      void this.toggleViewerToolbarCollapsed()
    })

    this.viewerToolbarEdgeOffsetInput.addEventListener('change', () => {
      void this.applyViewerToolbarEdgeOffset()
    })

    document.addEventListener('pointerdown', event => {
      if (!this.viewerToolbarMenuOpen) return
      if (!(event.target instanceof Node)) return
      if (
        this.viewerToolbarMenu.contains(event.target) ||
        this.viewerToolbarButton.contains(event.target)
      ) {
        return
      }
      this.closeViewerToolbarMenu()
    })
  }

  private async toggleViewerToolbarMenu() {
    if (this.viewerToolbarMenuOpen) {
      this.closeViewerToolbarMenu()
      return
    }
    this.closeDockMenu()
    this.closeDisplayMenu()
    await this.initialize()
    if (!this.isDevToolbarEnabled()) return
    this.openViewerToolbarMenu()
  }

  private openViewerToolbarMenu() {
    this.syncViewerToolbarMenuState()
    this.viewerToolbarMenu.hidden = false
    this.viewerToolbarMenuOpen = true
    this.viewerToolbarButton.setAttribute('aria-expanded', 'true')
  }

  private closeViewerToolbarMenu() {
    this.viewerToolbarMenu.hidden = true
    this.viewerToolbarMenuOpen = false
    this.viewerToolbarButton.setAttribute('aria-expanded', 'false')
  }

  private async applyViewerToolbarPlacement(placement: AcExToolbarPlacement) {
    await this.initialize()

    const plugin = this.getSimpleUiPlugin()
    if (!plugin) {
      this.showMessage('Simple UI plugin is not loaded', 'error')
      return
    }

    if (!plugin.setToolbarPlacement(placement)) {
      this.showMessage('Viewer toolbar is not available', 'error')
      return
    }

    this.syncViewerToolbarMenuState()
    this.showMessage(`Viewer toolbar position: ${placement}`, 'success')
  }

  private async toggleViewerToolbarVisibility() {
    await this.initialize()

    const plugin = this.getSimpleUiPlugin()
    if (!plugin) {
      this.showMessage('Simple UI plugin is not loaded', 'error')
      return
    }

    const nextVisible = !plugin.isToolbarVisible()
    if (!plugin.setToolbarVisible(nextVisible)) {
      this.showMessage('Viewer toolbar is not available', 'error')
      return
    }

    this.syncViewerToolbarMenuState()
    this.showMessage(
      nextVisible ? 'Viewer toolbar shown' : 'Viewer toolbar hidden',
      'success'
    )
  }

  private async toggleViewerToolbarCollapsed() {
    await this.initialize()

    const plugin = this.getSimpleUiPlugin()
    if (!plugin) {
      this.showMessage('Simple UI plugin is not loaded', 'error')
      return
    }

    const nextCollapsed = !plugin.isToolbarCollapsed()
    if (!plugin.setToolbarCollapsed(nextCollapsed)) {
      this.showMessage('Viewer toolbar collapse is not available', 'error')
      return
    }

    this.syncViewerToolbarMenuState()
    this.showMessage(
      nextCollapsed ? 'Viewer toolbar collapsed' : 'Viewer toolbar expanded',
      'success'
    )
  }

  private async applyViewerToolbarEdgeOffset() {
    await this.initialize()

    const plugin = this.getSimpleUiPlugin()
    if (!plugin) {
      this.showMessage('Simple UI plugin is not loaded', 'error')
      return
    }

    const offset = Number.parseInt(this.viewerToolbarEdgeOffsetInput.value, 10)
    if (!Number.isFinite(offset) || offset < 0) {
      this.syncViewerToolbarMenuState()
      this.showMessage('Edge inset must be a non-negative number', 'error')
      return
    }

    if (!plugin.setToolbarEdgeOffset(offset)) {
      this.showMessage('Viewer toolbar is not available', 'error')
      return
    }

    this.syncViewerToolbarMenuState()
    this.showMessage(`Toolbar edge inset: ${offset}px`, 'success')
  }

  private syncViewerToolbarMenuState() {
    const plugin = this.getSimpleUiPlugin()
    const enabled = this.isDevToolbarEnabled() && Boolean(plugin)
    const placement = plugin?.getToolbarPlacement() ?? 'right'
    const visible = plugin?.isToolbarVisible() ?? true
    const collapsed = plugin?.isToolbarCollapsed() ?? false
    const edgeOffset = plugin?.getToolbarEdgeOffset() ?? 8

    this.viewerToolbarPlacementButtons.forEach(button => {
      const isSelected = button.dataset.viewerToolbarPlacement === placement
      button.classList.toggle('is-selected', enabled && isSelected)
      button.disabled = !enabled
    })

    this.viewerToolbarVisibilityToggle.disabled = !enabled
    this.viewerToolbarVisibilityToggle.textContent = visible
      ? 'Hide Toolbar'
      : 'Show Toolbar'

    this.viewerToolbarCollapseToggle.disabled = !enabled
    this.viewerToolbarCollapseToggle.textContent = collapsed
      ? 'Expand Toolbar'
      : 'Collapse Toolbar'

    this.viewerToolbarEdgeOffsetInput.disabled = !enabled
    this.viewerToolbarEdgeOffsetInput.value = String(edgeOffset)

    this.toolbarLayoutSelect.disabled = !enabled
    if (enabled) {
      this.toolbarLayoutSelect.value = getCurrentDemoToolbarLayoutId()
    }

    this.viewerToolbarButton.textContent = 'Toolbar'
  }

  private setupDevToolbar() {
    this.devNewButton.addEventListener('click', () => {
      void this.createNewDrawing()
    })
    this.updateDevToolbarLabels()
  }

  private async applyToolbarLayout(presetId: string) {
    await this.initialize()

    const plugin = this.getSimpleUiPlugin()
    if (!plugin) {
      this.showMessage('Simple UI plugin is not loaded', 'error')
      return
    }

    applyDemoToolbarLayout(plugin, presetId)
    this.syncViewerToolbarMenuState()

    const label =
      DEMO_TOOLBAR_LAYOUTS.find(layout => layout.id === presetId)?.label ??
      presetId
    this.showMessage(`Toolbar layout: ${label}`, 'success')
  }

  private updateDevToolbarLabels() {
    const enabled = this.isDevToolbarEnabled()

    this.viewerToolbarButton.disabled = !enabled
    if (!enabled) {
      this.closeViewerToolbarMenu()
      this.closeDockMenu()
      this.closeDisplayMenu()
    }

    this.devToolbar.classList.toggle('is-disabled', !enabled)
    this.syncViewerToolbarMenuState()
    this.syncDockMenuState()
    this.syncDisplayMenuState()
  }

  private getSimpleUiPlugin(): AcApSimpleUiPlugin | undefined {
    if (!this.isInitialized) return undefined
    return AcApDocManager.instance.pluginManager.getPlugin(
      SIMPLE_UI_PLUGIN_NAME
    ) as AcApSimpleUiPlugin | undefined
  }

  private isLineWeightEnabled(): boolean {
    if (!this.isInitialized) return false
    const doc = AcApDocManager.instance.curDocument
    if (!doc) return false
    return Boolean(
      AcDbSysVarManager.instance().getVar('LWDISPLAY', doc.database)
    )
  }

  private isDevToolbarEnabled(): boolean {
    return this.hasOpenedFile
  }

  private async loadProjects(): Promise<void> {
    const endpoint = import.meta.env.VITE_PROJECTS_API_URL ??
      'http://127.0.0.1:8765/api/projects'
    try {
      const response = await fetch(endpoint)
      const payload = await response.json() as { projects?: unknown; error?: string }
      if (!response.ok || !Array.isArray(payload.projects)) {
        throw new Error(payload.error ?? `\u9879\u76ee\u5217\u8868\u52a0\u8f7d\u5931\u8d25\uff08HTTP ${response.status}\uff09`)
      }
      const projects = payload.projects.filter(
        (value): value is string => typeof value === 'string' && value.trim().length > 0
      )
      const savedProject = localStorage.getItem('huigongyun.currentProject')?.trim() ?? ''
      this.currentProject = projects.includes(savedProject) ? savedProject : (projects[0] ?? '')
      this.projectSelect.replaceChildren(
        ...projects.map(project => {
          const option = document.createElement('option')
          option.value = project
          option.textContent = project
          return option
        })
      )
      this.projectSelect.value = this.currentProject
      this.projectSelect.disabled = projects.length === 0
      this.projectSelector.classList.toggle('is-loading', false)
      this.cadRegionAnalysis?.setProject(this.currentProject)
      if (!projects.length) {
        this.projectSelect.innerHTML = '<option value="">\u672a\u627e\u5230\u9879\u76ee</option>'
      }
    } catch (error) {
      this.projectSelector.classList.toggle('is-loading', false)
      this.projectSelect.disabled = true
      this.projectSelect.innerHTML = '<option value="">\u9879\u76ee\u5217\u8868\u52a0\u8f7d\u5931\u8d25</option>'
      log.warn('\u9879\u76ee\u5217\u8868\u52a0\u8f7d\u5931\u8d25', error)
      this.showMessage('\u9879\u76ee\u5217\u8868\u52a0\u8f7d\u5931\u8d25\uff0c\u8bf7\u786e\u8ba4\u540e\u7aef\u5df2\u542f\u52a8', 'error')
    }
  }

  private async initialize() {
    if (this.isInitialized) return

    try {
      applyUiTheme('dark', this.viewerPane)

      const openProf = isOpenProfMode()
      const useWorkers = openProf ? isWorkerOpenMode() : true
      AcApDocManager.createInstance({
        container: this.container,
        busyIndicatorHost: this.viewerPane,
        autoResize: true,
        baseUrl: 'https://cdn.jsdelivr.net/gh/mlightcad/cad-data@main/',
        commandAliases: EXAMPLE_COMMAND_ALIASES,
        // OPENPROF default: main-thread MTEXT (skip worker transfer cost).
        useMainThreadDraw: openProf ? !useWorkers : false,
        openDocumentDefaults: {
          minimumChunkSize: 1000,
          mode: AcEdOpenMode.Write,
          progressiveRendering: false,
          sysVars: {
            lwdisplay: false
          }
        },
        webworkerFileUrls: {
          mtextRender: `./workers/${MTEXT_RENDERER_WORKER_FILE}`,
          dwgParser: `./workers/${LIBREDWG_PARSER_WORKER_FILE}`
        },
        htmlViewerRuntimeUrl: './viewer-runtime.iife.js'
      })
      if (openProf) {
        const w = window as Window & { __OPEN_MODE__?: string }
        w.__OPEN_MODE__ = useWorkers ? 'worker-mtext' : 'main-mtext'
        console.log(`[openprof] mode=${w.__OPEN_MODE__}`)
      }

      registerLazyPlugins()

      this.cadRegionAnalysis = new CadRegionAnalysisController({
        endpoint:
          import.meta.env.VITE_CAD_REGION_API_URL ??
          'http://127.0.0.1:8765/api/cad/regions/analyze',
        project: this.currentProject
      })

      await registerSimpleUiPlugin(AcApDocManager.instance.pluginManager, {
        host: this.viewerPane,
        dockPanel: {
          defaultOpen: false,
          defaultHeight: 240,
          defaultWidth: 280
        },
        toolbar: {
          placement: 'right',
          items: [
            toolbarPreset('select'),
            toolbarPreset('pan'),
            {
              id: 'analyze-cad-region',
              label: '识别选中区域',
              icon: CAD_REGION_SELECT_ICON,
              action: () => void this.analyzeSelectedCadRegion(),
              requiresDocument: true
            },
            {
              id: 'capture-manual-regions',
              label: '手工多框识别',
              icon: CAD_REGION_MULTI_SELECT_ICON,
              action: () => void this.captureManualCadRegions(),
              requiresDocument: true
            },
            {
              id: 'analyze-automatic-regions',
              label: '自动识别预览',
              icon: CAD_REGION_AUTO_SCAN_ICON,
              action: () => void this.previewAutomaticCadRegions(),
              requiresDocument: true
            },
            {
              id: 'toggle-cad-background',
              label: '切换背景色',
              icon: CAD_BACKGROUND_ICON,
              action: () => this.toggleCadBackground(),
              requiresDocument: true
            },
            { type: 'separator', id: 'sep-core-tools' },
            toolbarPreset('zoom-extent'),
            toolbarPreset('zoom-window'),
            toolbarPreset('layer'),
            toolbarPreset('export'),
            toolbarPreset('annotation'),
            toolbarPreset('rev-vis'),
            { type: 'separator', id: 'sep-settings' },
            toolbarPreset('toolbar-placement'),
            toolbarPreset('theme'),
            toolbarPreset('locale')
          ],
          collapsible: true
        }
      })

      AcApDocManager.instance.events.documentActivated.addEventListener(
        args => {
          document.title = args.doc.docTitle
          this.onFileOpened()
          this.finishLoadingState()
          this.updateDevToolbarLabels()
        }
      )

      AcApDocManager.instance.events.documentToBeOpened.addEventListener(() => {
        this.setLoadingState(true)
      })

      this.isInitialized = true
      this.updateDevToolbarLabels()
    } catch (error) {
      log.error('Failed to initialize CAD viewer:', error)
      this.showMessage('Failed to initialize CAD viewer', 'error')
    }
  }

  private toggleCadBackground(): void {
    const view = AcApDocManager.instance.curView as AcTrView2d
    const database = AcApDocManager.instance.curDocument.database
    this.highContrastDisplay = !this.highContrastDisplay
    view.backgroundColor = this.highContrastDisplay ? 0x202124 : 0xffffff
    view.syncDisplaySysVars(database)
    view.backgroundColor = this.highContrastDisplay ? 0x202124 : 0xffffff
    this.showMessage(
      this.highContrastDisplay ? '已切换为深色背景' : '已切换为浅色背景',
      'success'
    )
  }

  private async analyzeSelectedCadRegion() {
    if (!this.cadRegionAnalysis) {
      this.showMessage('区域识别模块尚未初始化', 'error')
      return
    }

    this.showMessage('正在生成区域图片并提取 CAD 图元...', 'info')
    try {
      const result = await this.cadRegionAnalysis.analyzeSelection()
      this.showMessage(
        `区域 ${result.regionId} 已保存，共提取 ${result.entityCount} 个图元`,
        'success'
      )
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error)
      this.showMessage(message, 'error')
    }
  }

  private async captureManualCadRegions() {
    if (!this.cadRegionAnalysis) {
      this.showMessage('区域识别模块尚未初始化', 'error')
      return
    }

    this.showMessage('请在图纸上连续拖拽框选多个区域，完成后点击确认生成。', 'info')
    try {
      const results = await this.cadRegionAnalysis.captureManualRegions()
      const successCount = results.filter(result => result.response).length
      this.showMessage(
        `手工多框识别完成：确认 ${results.length} 个区域，成功保存 ${successCount} 个`,
        successCount > 0 ? 'success' : 'error'
      )
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error)
      this.showMessage(message, 'error')
    }
  }

  private async previewAutomaticCadRegions() {
    if (!this.cadRegionAnalysis) {
      this.showMessage('区域识别模块尚未初始化', 'error')
      return
    }

    const strategy = this.cadRegionAnalysis.getAutomaticStrategy()
    const strategyLabel = strategy === 'native-structure-v3'
      ? '方案 A：CAD 原生结构识别'
      : strategy === 'recursive-gap-v2'
        ? '新版递归空白切分'
        : '旧版网格切分'
    this.showMessage(
      `正在使用${strategyLabel}生成候选框，请检查后确认...`,
      'info'
    )
    try {
      const results = await this.cadRegionAnalysis.previewAutomaticRegions()
      const successCount = results.filter(result => result.response).length
      this.showMessage(
        `自动识别完成：确认 ${results.length} 个候选区域，成功保存 ${successCount} 个`,
        successCount > 0 ? 'success' : 'error'
      )
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error)
      this.showMessage(message, 'error')
    }
  }

  private setupFileHandling() {
    this.fileInput.addEventListener('change', event => {
      const file = (event.target as HTMLInputElement).files?.[0]
      if (file) {
        void this.loadLocalFile(file)
      }
      this.fileInput.value = ''
    })

    this.centerOpenButton.addEventListener('click', () => {
      this.fileInput.click()
    })
  }

  private setupPredefinedFileActions() {
    this.predefinedButtons.forEach(button => {
      button.addEventListener('click', () => {
        const url = button.dataset.fileUrl
        if (!url) return
        this.predefinedButtons.forEach(item => item.classList.remove('active'))
        button.classList.add('active')
        this.updateFileSidebarSubtitle(button.textContent?.trim() || '')
        this.setFileSidebarExpanded(false)
        void this.loadPredefinedFile(url)
      })
    })
  }

  private setupMobileSidebar() {
    this.fileSidebarToggle.addEventListener('click', () => {
      this.setFileSidebarExpanded(!this.isFileSidebarOpen())
    })

    document.addEventListener('pointerdown', event => {
      if (!this.isMobileLayout() || !this.isFileSidebarOpen()) {
        return
      }

      const target = event.target
      if (!(target instanceof Node)) return
      if (
        this.fileSidebarToggle.contains(target) ||
        this.fileSidebarBody.contains(target)
      ) {
        return
      }
      this.setFileSidebarExpanded(false)
    })

    window.addEventListener('resize', () => {
      if (!this.isMobileLayout()) {
        this.setFileSidebarExpanded(false)
        return
      }
      if (this.isFileSidebarOpen()) {
        this.positionMobileFilePopover()
      }
    })
  }

  private isMobileLayout() {
    return isCompactUiLayout()
  }

  private isFileSidebarOpen(): boolean {
    return this.isMobileLayout()
      ? this.fileSidebarBody.classList.contains('file-sidebar-popover')
      : this.fileSidebar.classList.contains('expanded')
  }

  private setFileSidebarExpanded(expanded: boolean) {
    if (this.isMobileLayout()) {
      this.fileSidebar.classList.toggle('expanded', expanded)
      this.fileSidebarToggle.setAttribute('aria-expanded', String(expanded))
      this.fileSidebarBody.classList.toggle('file-sidebar-popover', expanded)
      if (expanded) {
        this.positionMobileFilePopover()
      } else {
        this.fileSidebarBody.style.top = ''
        this.fileSidebarBody.style.maxHeight = ''
      }
      return
    }

    this.fileSidebar.classList.toggle('expanded', expanded)
    this.fileSidebarToggle.setAttribute('aria-expanded', String(expanded))
  }

  private positionMobileFilePopover() {
    const rect = this.fileSidebarToggle.getBoundingClientRect()
    const gap = 4
    const viewportInset = 8
    const top = rect.bottom + gap
    const maxHeight = Math.max(
      120,
      Math.min(
        window.innerHeight * 0.5,
        360,
        window.innerHeight - top - viewportInset
      )
    )

    this.fileSidebarBody.style.top = `${top}px`
    this.fileSidebarBody.style.maxHeight = `${maxHeight}px`
  }

  private updateFileSidebarSubtitle(label: string) {
    this.fileSidebarSubtitle.textContent = label || 'Tap to browse sample files'
  }

  private async createNewDrawing() {
    await this.initialize()

    if (!this.isInitialized) return

    this.clearMessages()

    try {
      const cmd = new AcApQNewCmd()
      await cmd.execute(AcApDocManager.instance.context)
      this.predefinedButtons.forEach(item => item.classList.remove('active'))
      this.updateFileSidebarSubtitle('Tap to browse sample files')
      this.showMessage('New drawing created', 'success')
    } catch (error) {
      log.error('Error creating new drawing:', error)
      this.showMessage(`Error creating new drawing: ${error}`, 'error')
      this.finishLoadingState()
    }
  }

  private async loadLocalFile(file: File) {
    this.currentRunId = createRunId()
    this.cadRegionAnalysis?.setRunId(this.currentRunId)
    await this.initialize()

    const fileName = file.name.toLowerCase()
    if (!fileName.endsWith('.dxf') && !fileName.endsWith('.dwg')) {
      this.showMessage('Please select a DXF or DWG file', 'error')
      return
    }

    this.clearMessages()

    let fileContent: ArrayBuffer | null = null
    try {
      fileContent = await this.readFile(file)
      if (fileName.endsWith('.dwg')) {
        try {
          await this.uploadDwgForConversion(file)
        } catch (error) {
          const message = error instanceof Error ? error.message : String(error)
          log.warn('DWG 转 DXF 失败，继续打开原始 DWG:', error)
          this.showMessage(`DWG 已打开，但 DXF 转换失败：${message}`, 'info')
        }
      }
      const openProf = isOpenProfMode()
      if (openProf) {
        installOpenProfConsoleCapture()
        // OPENPROF is session-scoped (isDbVar: false). Must be set before
        // onBeforeOpenDocument 鈫?AcApOpenFileProfiler.begin().
        AcDbSysVarManager.instance().setVar(
          AcDbSystemVariables.OPENPROF,
          true,
          AcApDocManager.instance.curDocument.database
        )
      }
      const progressiveOpen = shouldUseProgressiveOpen(file, this.currentProject)
      const options: AcApOpenDatabaseOptions = {
        minimumChunkSize: 1000,
        mode: progressiveOpen ? AcEdOpenMode.Read : AcEdOpenMode.Write,
        progressiveRendering: progressiveOpen,
        sysVars: {
          lwdisplay: false
        }
      }
      if (progressiveOpen) {
        this.showMessage('检测到复杂 CAD 图纸，正在分阶段加载，请稍候...', 'info')
      }

      const openStartedAt = performance.now()
      const success = await AcApDocManager.instance.openDocument(
        file.name,
        fileContent,
        options
      )
      if (openProf) {
        const w = window as Window & {
          __OPEN_WALL_MS__?: number
          __OPEN_SUCCESS__?: boolean
          __OPEN_ENTITY_STATS__?: Record<string, number>
        }
        w.__OPEN_WALL_MS__ = performance.now() - openStartedAt
        w.__OPEN_SUCCESS__ = success
        try {
          const db = AcApDocManager.instance.curDocument.database
          const counts: Record<string, number> = {
            modelSpace: 0,
            paperLike: 0
          }
          const modelId = db.tables.blockTable.modelSpace.objectId
          for (const btr of db.tables.blockTable.newIterator()) {
            let n = 0
            for (const _entity of btr.newIterator()) n++
            if (btr.objectId === modelId || btr.isModelSapce) counts.modelSpace = n
            else if (btr.isPaperSapce) counts.paperLike += n
            counts.blocks = (counts.blocks ?? 0) + 1
            counts.blockEntities = (counts.blockEntities ?? 0) + n
          }
          w.__OPEN_ENTITY_STATS__ = counts
        } catch {
          // optional diagnostics
        }
      }

      if (success) {
        await this.selectBestLayoutAfterOpen(file.name)
        this.predefinedButtons.forEach(item => item.classList.remove('active'))
        this.updateFileSidebarSubtitle('Tap to browse sample files')
        this.showMessage(`Successfully loaded: ${file.name}`, 'success')
      } else {
        this.showMessage(`Failed to load: ${file.name}`, 'error')
      }
    } catch (error) {
      log.error('Error loading file:', error)
      this.showMessage(`Error loading file: ${error}`, 'error')
    } finally {
      fileContent = null
      this.finishLoadingState()
    }
  }

  private async loadPredefinedFile(url: string) {
    this.currentRunId = createRunId()
    this.cadRegionAnalysis?.setRunId(this.currentRunId)
    await this.initialize()
    this.clearMessages()

    try {
      const options: AcApOpenDatabaseOptions = {
        minimumChunkSize: 1000,
        mode: AcEdOpenMode.Write
      }

      const success = await AcApDocManager.instance.openUrl(url, options)

      if (success) {
        const fileName = this.getFileNameFromUrl(url)
        await this.selectBestLayoutAfterOpen(fileName)
        this.showMessage(`Successfully loaded: ${fileName}`, 'success')
      } else {
        this.showMessage(
          `Failed to load: ${this.getFileNameFromUrl(url)}`,
          'error'
        )
      }
    } catch (error) {
      log.error('Error loading predefined file:', error)
      this.showMessage(`Error loading file: ${error}`, 'error')
    } finally {
      this.finishLoadingState()
    }
  }

  private onFileOpened() {
    this.hasOpenedFile = true
    this.updateEmptyStateVisibility()
    this.updateDevToolbarLabels()
  }

  private setLoadingState(loading: boolean) {
    this.isLoadingFile = loading
    this.updateEmptyStateVisibility()
  }

  private finishLoadingState() {
    this.isLoadingFile = false
    this.updateEmptyStateVisibility()
  }

  private updateEmptyStateVisibility() {
    this.emptyState.classList.toggle(
      'hidden',
      this.hasOpenedFile || this.isLoadingFile
    )
  }

  private getFileNameFromUrl(url: string) {
    const paths = url.split('/')
    return paths[paths.length - 1] || url
  }

  private async selectBestLayoutAfterOpen(drawingName = ''): Promise<void> {
    const database = AcApDocManager.instance.curDocument.database
    const modelSpaceId = database.tables.blockTable.modelSpace.objectId
    const currentSpaceId = database.currentSpaceId
    const currentCount = countLayoutEntities(database, currentSpaceId)
    const currentIsModelSpace = currentSpaceId === modelSpaceId
    const project = this.currentProject
    const documentName = drawingName || AcApDocManager.instance.curDocument.fileName || ''
    const isProjectB = /项目B|学校配电工程|询价图纸/i.test(`${project} ${documentName}`)

    log.info(
      `[布局诊断] project=${project || '(未指定)'} drawing=${documentName || '(未知)'} ` +
        `currentSpace=${currentSpaceId} modelSpace=${modelSpaceId} currentCount=${currentCount}`
    )

    let bestLayout: { id: string; name: string; count: number } | undefined
    for (const layout of database.objects.layout.newIterator()) {
      const layoutId = layout.blockTableRecordId
      if (layoutId === modelSpaceId) continue
      const count = countLayoutEntities(database, layoutId)
      if (count === 0) continue
      const candidate = {
        id: layoutId,
        name: layout.layoutName,
        count
      }
      log.info(`[布局诊断] layout=${candidate.name} id=${candidate.id} count=${candidate.count}`)
      if (
        !bestLayout ||
        (isProjectB && /电气|electrical/i.test(candidate.name) &&
          !/电气|electrical/i.test(bestLayout.name)) ||
        (candidate.count > bestLayout.count &&
          !(isProjectB && /电气|electrical/i.test(bestLayout.name)))
      ) {
        bestLayout = candidate
      }
    }

    if (!bestLayout) {
      log.info(`当前空间包含 ${currentCount} 个实体，未找到非空纸空间布局`)
      return
    }

    const shouldSwitch = isProjectB
      ? currentSpaceId !== bestLayout.id
      : currentIsModelSpace && bestLayout.count > currentCount
    if (!shouldSwitch && !isProjectB) return

    log.info(
      `当前布局实体数为 ${currentCount}，切换到 ${bestLayout.name}（${bestLayout.count} 个实体）`
    )
    if (shouldSwitch) {
      acdbHostApplicationServices().layoutManager.setCurrentLayoutBtrId(bestLayout.id)
    }
    await waitForLayoutReady(database, bestLayout.id)
    const view = AcApDocManager.instance.curView as AcTrView2d
    view.syncDisplaySysVars(database)
    if (this.highContrastDisplay) {
      view.backgroundColor = 0x202124
    }
    view.zoomToFitDrawing()
    log.info(
      `[布局诊断] 已切换布局=${bestLayout.name} currentSpace=${database.currentSpaceId} ` +
        `processing=${view.isProcessingEntities}`
    )
    this.showMessage(`已切换到布局：${bestLayout.name}`, 'info')
  }
  private async uploadDwgForConversion(file: File): Promise<void> {
    const project = this.currentProject.trim()
    if (!project) {
      this.showMessage('未指定项目，跳过 DWG 转 DXF', 'info')
      return
    }
    this.showMessage('正在上传 DWG 并转换为 DXF，请稍候...', 'info')
    const bytes = new Uint8Array(await this.readFile(file))
    let binary = ''
    const chunkSize = 0x8000
    for (let offset = 0; offset < bytes.length; offset += chunkSize) {
      binary += String.fromCharCode(...bytes.subarray(offset, offset + chunkSize))
    }
    const endpoint = import.meta.env.VITE_DWG_CONVERTER_API_URL ??
      'http://127.0.0.1:8765/api/cad/drawings/convert'
    const response = await fetch(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ project, drawingName: file.name, fileDataBase64: btoa(binary) })
    })
    const payload = await response.json().catch(() => ({})) as { error?: string; message?: string }
    if (!response.ok) {
      throw new Error(payload.error ?? `DWG 转换失败（HTTP ${response.status}）`)
    }
    this.showMessage(payload.message ?? 'DWG 已转换为 DXF', 'success')
  }

  private readFile(file: File): Promise<ArrayBuffer> {
    return new Promise((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(reader.result as ArrayBuffer)
      reader.onerror = () => reject(reader.error)
      reader.readAsArrayBuffer(file)
    })
  }

  private showMessage(
    message: string,
    type: 'success' | 'error' | 'info' = 'info'
  ) {
    this.clearMessages()

    const popup = document.createElement('div')
    popup.className = `popup-message ${type}`
    popup.textContent = message
    popup.style.position = 'fixed'
    popup.style.top = '1rem'
    popup.style.left = '50%'
    popup.style.transform = 'translateX(-50%)'
    popup.style.zIndex = '1000'
    popup.style.padding = '0.75rem 1.25rem'
    popup.style.borderRadius = '8px'
    popup.style.boxShadow = '0 2px 8px rgba(0,0,0,0.25)'
    popup.style.fontSize = '0.95rem'
    popup.style.opacity = '0.98'
    popup.style.transition = 'opacity 0.2s'

    if (type === 'error') {
      popup.style.background = '#fee2e2'
      popup.style.color = '#b91c1c'
      popup.style.border = '1px solid #fecaca'
    } else if (type === 'success') {
      popup.style.background = '#dcfce7'
      popup.style.color = '#166534'
      popup.style.border = '1px solid #bbf7d0'
    } else {
      popup.style.background = '#e5e7eb'
      popup.style.color = '#111827'
      popup.style.border = '1px solid #d1d5db'
    }

    document.body.appendChild(popup)

    setTimeout(() => {
      popup.style.opacity = '0'
      setTimeout(() => {
        popup.remove()
      }, 200)
    }, 1200)
  }

  private clearMessages() {
    document.querySelectorAll('.popup-message').forEach(el => el.remove())
  }
}

function createRunId(): string {
  const timestamp = new Date().toISOString().replace(/[-:.]/g, "").replace(/Z$/, "Z")
  const random = Math.random().toString(36).slice(2, 8)
  return `run_${timestamp}_${random}`
}

function shouldUseProgressiveOpen(file: File, project: string): boolean {
  return (
    /项目C|厂房配电资料更新/i.test(project) ||
    /图纸版本对比/i.test(file.name)
  )
}

async function waitForLayoutReady(
  database: AcDbDatabase,
  layoutBtrId: string,
  timeoutMs = 30000
): Promise<void> {
  const startedAt = performance.now()
  const view = AcApDocManager.instance.curView as AcTrView2d
  while (
    database.currentSpaceId !== layoutBtrId ||
    view.isProcessingEntities
  ) {
    if (performance.now() - startedAt >= timeoutMs) {
      log.warn(
        `[布局诊断] 等待布局超时 target=${layoutBtrId} ` +
          `current=${database.currentSpaceId} processing=${view.isProcessingEntities}`
      )
      return
    }
    await new Promise<void>(resolve => setTimeout(resolve, 100))
  }
  await new Promise<void>(resolve => requestAnimationFrame(() => resolve()))
}
function countLayoutEntities(database: AcDbDatabase, layoutBtrId: string): number {
  const block = database.tables.blockTable.getIdAt(layoutBtrId)
  if (!block) return 0
  let count = 0
  for (const _entity of block.newIterator()) count += 1
  return count
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', () => {
    injectAppShellResponsiveStyles()
    new CadViewerApp()
  })
} else {
  injectAppShellResponsiveStyles()
  new CadViewerApp()
}
