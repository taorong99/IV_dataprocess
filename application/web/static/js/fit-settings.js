// 数据集设置与临时 UI 状态。持久状态仅使用后端的 unfitted / fitted。
window.fitSettings = (() => {
  let context = null;
  let defaults = null;
  let config = null;
  let loading = false;
  let saving = false;
  let running = false;
  let dirty = false;
  let requestId = 0;
  let initialized = false;
  const lockedControls = new Map();
  const byId = id => document.getElementById(id);
  const currentMatches = target => target &&
    window.datasetManager?.getCurrentUser() === target.username &&
    window.datasetManager?.getCurrentDataset() === target.dataset;

  function showError(message = '') {
    const element = byId('fitSettingsError');
    element.textContent = message;
    element.hidden = !message;
  }

  function render() {
    const disabled = !context || !config || loading || saving || running;
    byId('fitSettingsRsg').disabled = disabled;
    byId('btnSaveFitSettings').disabled = disabled;
    byId('btnResetFitSettings').disabled = disabled;
    const status = byId('fitSettingsStatus');
    // 只有设置本身待生效才提示；文件变化引起的 unfitted 不代表设置有变化。
    const needsRefit = config?.fit_state === 'unfitted' && config?.settings_pending === true;
    status.textContent = running ? '拟合中…' : loading ? '加载设置中…' : saving ? '保存中…' :
      dirty ? '设置未保存' : needsRefit ? '设置已修改，重新拟合后生效' : '';
    status.className = `small ${dirty || needsRefit ? 'text-danger' : 'text-muted'}`;
    const process = byId('btnProcess');
    if (process) {
      const uploading = typeof isUploading !== 'undefined' && isUploading;
      const reason = !context ? '请先选择用户和数据集' :
        loading ? '正在加载分析设置，请稍候' :
        saving ? '正在保存分析设置，请稍候' :
        running ? '正在拟合，请等待本轮完成' :
        !config ? '分析设置加载失败，请重新选择数据集' :
        dirty ? '请先保存分析设置，再执行拟合' :
        uploading ? '正在上传文件，请等待上传完成' :
        !window.datasetManager?.getFileCounts().inputCount ? '请先上传数据文件，再执行拟合' : '';
      process.disabled = Boolean(reason);
      process.title = reason || '使用已保存的分析设置执行拟合';
      const trigger = byId('processButtonTrigger');
      if (trigger) {
        trigger.setAttribute('data-disabled', String(process.disabled));
        trigger.tabIndex = process.disabled ? 0 : -1;
      }
      const hint = byId('processDisabledHint');
      if (hint) hint.textContent = reason;
    }
  }

  function fill(settings) {
    const millivolts = settings.v_sg * 1000;
    byId('fitVsg').value = millivolts.toFixed(2);
    byId('fitRsgMethod').value = settings.rsg_method;
    updateMethodHint();
  }

  function updateMethodHint() {
    const select = byId('fitRsgMethod');
    select.title = select.selectedOptions[0]?.title || '';
  }

  function getSettings() {
    if (!context || !config || loading || saving) throw new Error('请等待分析设置加载完成');
    const millivolts = Number(Number(byId('fitVsg').value).toFixed(2));
    const voltage = millivolts / 1000;
    if (!Number.isFinite(millivolts) || !Number.isFinite(voltage) || voltage <= 0) {
      throw new Error('Vsg 必须是有限正数，最小为 0.01 mV');
    }
    const method = byId('fitRsgMethod').value;
    if (!['static', 'differential'].includes(method)) throw new Error('请选择有效的 Rsg 计算方式');
    return { v_sg: voltage, rsg_method: method };
  }

  function init() {
    if (initialized || !byId('fitSettingsPanel')) return;
    initialized = true;
    ['fitVsg', 'fitRsgMethod'].forEach(id => byId(id).addEventListener('input', () => {
      dirty = true;
      updateMethodHint();
      showError();
      try { getSettings(); } catch (error) { showError(error.message); }
      render();
    }));
    byId('fitVsg').addEventListener('change', () => {
      try { byId('fitVsg').value = (getSettings().v_sg * 1000).toFixed(2); }
      catch (error) { showError(error.message); }
    });
    byId('fitRsgMethod').addEventListener('change', updateMethodHint);
    byId('btnSaveFitSettings').addEventListener('click', () => save(false));
    byId('btnResetFitSettings').addEventListener('click', () => save(true));
    // 面板随内容增高，上限由左侧实际高度决定，不反向撑高父行。
    const left = byId('uploadControlsColumn');
    if (typeof ResizeObserver !== 'undefined' && left) {
      new ResizeObserver(() => {
        byId('uploadSettingsRow').style.setProperty('--upload-controls-height', `${left.getBoundingClientRect().height}px`);
      }).observe(left);
    }
    render();
  }

  async function load(username, dataset) {
    init();
    const target = username && dataset ? { username, dataset } : null;
    // 拟合期间的结果列表刷新不重置面板，也不重新启用控件。
    if (running && context?.username === username && context?.dataset === dataset) return;
    const id = ++requestId;
    context = target;
    config = null;
    defaults = null;
    dirty = false;
    loading = Boolean(target);
    saving = false;
    byId('fitSettingsContext').textContent = target ? `${username} / ${dataset}` : '请先选择数据集';
    byId('fitVsg').value = '';
    byId('fitRsgMethod').value = 'static';
    showError();
    render();
    if (!target) return;
    try {
      const response = await getFitConfig(username, dataset);
      if (id !== requestId || !currentMatches(target)) return;
      if (!response.success) throw new Error(response.message || '加载设置失败');
      config = response;
      defaults = response.defaults;
      fill(config.settings);
    } catch (error) {
      if (id === requestId && currentMatches(target)) showError(error.message);
    } finally {
      if (id === requestId && currentMatches(target)) { loading = false; render(); }
    }
  }

  async function save(reset) {
    if (loading || saving || running || !config) return;
    const target = context;
    const id = requestId;
    try {
      const settings = reset ? { ...defaults } : getSettings();
      saving = true;
      showError();
      render();
      const response = await saveFitConfig(target.username, target.dataset, settings);
      if (id !== requestId || !currentMatches(target)) return;
      if (!response.success) throw new Error(response.message || '保存设置失败');
      config = response;
      dirty = false;
      fill(config.settings);
    } catch (error) {
      if (id === requestId && currentMatches(target)) showError(error.message);
    } finally {
      if (id === requestId) { saving = false; render(); }
    }
  }

  function setRunning(value) {
    if (value && (dirty || loading || saving || !config)) {
      throw new Error(dirty ? '请先保存分析设置，再执行拟合' : '请等待分析设置加载或保存完成');
    }
    running = value;
    if (value) {
      config.fit_state = 'unfitted';
      config.config_exists = true;
      showError();
      document.querySelectorAll('#username, #dataset, #btnNewUser, #btnNewDataset, #btnDeleteDataset, #datafiles, #fileList .btn-danger, .remove-file-btn')
        .forEach(element => { lockedControls.set(element, element.disabled); element.disabled = true; });
    } else {
      lockedControls.forEach((disabled, element) => { element.disabled = disabled; });
      lockedControls.clear();
      document.querySelectorAll('#fileList .btn-danger').forEach(button => { button.disabled = false; });
    }
    byId('dragDropArea')?.setAttribute('aria-disabled', String(value));
    render();
  }

  function applyResult(response) {
    if (!config) return;
    config.fit_state = response.fit_state === 'fitted' ? 'fitted' : 'unfitted';
    if (typeof response.settings_pending === 'boolean') config.settings_pending = response.settings_pending;
    if (config.fit_state === 'fitted') config.settings_pending = false;
    if (response.settings) {
      config.settings = response.settings;
      fill(response.settings);
      dirty = false;
    }
    if (!response.success) showError(response.message || '拟合失败，请重新拟合');
    render();
  }

  return { init, load, getSettings, setRunning, applyResult, refreshControls: render,
    hasUnsavedChanges: () => dirty,
    isRunning: () => running, isBusy: () => loading || saving || running };
})();

document.addEventListener('DOMContentLoaded', () => window.fitSettings.init());
