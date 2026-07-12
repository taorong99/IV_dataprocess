// static/js/web-tools.js
/**
 * Web 绘图工具入口 - 管理工具按钮和参数弹窗的基础交互。
 */

// 使用立即执行函数隔离模块作用域，避免污染全局变量。
(function() {
  let initialized = false;
  let btnJcFitTool;
  let btnMultiIvTool;
  let jcFitModal;
  let multiIvModal;
  let stateSyncTimer;
  const TOOL_MODAL_IDS = ['jcFitToolModal', 'multiIvToolModal'];

  // 按 id 获取页面元素，避免重复书写 document.getElementById。
  function getElement(id) {
    return document.getElementById(id);
  }

  // 获取当前选择的用户，优先复用 datasetManager 的状态。
  function getCurrentUser() {
    if (window.datasetManager && window.datasetManager.getCurrentUser) {
      return window.datasetManager.getCurrentUser();
    }
    const userSelect = getElement('username');
    return userSelect ? userSelect.value : '';
  }

  // 获取当前选择的数据集，优先复用 datasetManager 的状态。
  function getCurrentDataset() {
    if (window.datasetManager && window.datasetManager.getCurrentDataset) {
      return window.datasetManager.getCurrentDataset();
    }
    const datasetSelect = getElement('dataset');
    return datasetSelect ? datasetSelect.value : '';
  }

  // 判断当前是否已经选中用户和数据集。
  function hasSelectedDataset() {
    return Boolean(getCurrentUser() && getCurrentDataset());
  }

  // 设置输入控件的值，元素不存在时直接跳过。
  function setValue(id, value) {
    const el = getElement(id);
    if (el) el.value = value;
  }

  // 设置复选框状态，元素不存在时直接跳过。
  function setChecked(id, checked) {
    const el = getElement(id);
    if (el) el.checked = checked;
  }

  // 根据 Ic 单位下拉框实时更新 Jc 表格表头单位。
  function updateJcIcUnitHeader() {
    const unitSelect = getElement('jcToolIcUnit');
    const header = getElement('jcToolIcUnitHeader');
    if (unitSelect && header) {
      header.textContent = unitSelect.value || 'uA';
    }
  }

  // 隐藏指定弹窗内的错误提示。
  function hideError(id) {
    const errorEl = getElement(id);
    if (!errorEl) return;
    errorEl.textContent = '';
    errorEl.style.display = 'none';
  }

  // 提示用户先选择用户和数据集。
  function showDatasetRequiredMessage() {
    if (window.showProcessResult) {
      window.showProcessResult('请先选择用户和数据集', false);
    }
  }

  // 判断两个工具弹窗中是否有一个处于打开状态。
  function isToolModalOpen() {
    // 逐个检查工具弹窗是否带有 Bootstrap 的 show 状态。
    return TOOL_MODAL_IDS.some(function(id) {
      const modalEl = getElement(id);
      return modalEl && modalEl.classList.contains('show');
    });
  }

  // 将工具弹窗移动到 body 顶层，避免嵌套组件造成遮罩层压住弹窗。
  function moveModalToBody(modalEl) {
    if (!modalEl || modalEl.parentElement === document.body) return;

    document.body.appendChild(modalEl);
  }

  // 保护工具弹窗的静态遮罩，避免被其他全局 modal 清理逻辑误删。
  function protectToolModalBackdropEvents() {
    if (document.body.dataset.toolModalBackdropProtected === '1') return;

    // 捕获阶段优先拦截 backdrop 点击，阻止 image-viewer 的全局 closeAllModals。
    document.addEventListener('click', function(event) {
      if (!isToolModalOpen()) return;
      if (!event.target.classList.contains('modal-backdrop')) return;

      event.preventDefault();
      event.stopImmediatePropagation();
    }, true);

    // 工具弹窗打开时禁用 Esc 关闭，避免误触导致参数丢失。
    document.addEventListener('keydown', function(event) {
      if (!isToolModalOpen()) return;
      if (event.key !== 'Escape' && event.key !== 'Esc') return;

      event.preventDefault();
      event.stopImmediatePropagation();
    }, true);

    document.body.dataset.toolModalBackdropProtected = '1';
  }

  // 创建 Jc 表格中的文本输入框。
  function createTextInput(value = '') {
    const input = document.createElement('input');
    input.className = 'form-control form-control-sm';
    input.type = 'text';
    input.value = value;
    return input;
  }

  // 渲染 Jc 拟合弹窗的临时表格行。
  function renderJcFitSkeletonRows() {
    const tbody = getElement('jcFitRows');
    if (!tbody) return;

    tbody.innerHTML = '';
    for (let rowIndex = 0; rowIndex < 5; rowIndex += 1) {
      // 阶段 7 先生成可编辑骨架行，后续阶段会接入预填、增删和校验。
      const tr = document.createElement('tr');

      const sizeCell = document.createElement('td');
      sizeCell.appendChild(createTextInput());

      const icCell = document.createElement('td');
      icCell.appendChild(createTextInput());

      const actionCell = document.createElement('td');
      actionCell.className = 'text-end';
      const removeButton = document.createElement('button');
      removeButton.className = 'btn btn-outline-secondary btn-sm';
      removeButton.type = 'button';
      removeButton.textContent = '删除';
      removeButton.disabled = true;
      actionCell.appendChild(removeButton);

      tr.append(sizeCell, icCell, actionCell);
      tbody.appendChild(tr);
    }
  }

  // 渲染多 IV 绘图弹窗的文件列表占位内容。
  function renderMultiIvSkeletonList() {
    const fileList = getElement('multiIvFileList');
    if (!fileList) return;

    fileList.innerHTML = '';
    const emptyState = document.createElement('div');
    emptyState.className = 'tool-empty-state';
    emptyState.textContent = '暂无可选文件';
    fileList.appendChild(emptyState);
  }

  // 重置工具弹窗的位置，避免上次拖动影响下一次打开。
  function resetDialogPosition(modalEl) {
    const dialog = modalEl ? modalEl.querySelector('.tool-modal-dialog') : null;
    if (!dialog) return;

    dialog.dataset.dragX = '0';
    dialog.dataset.dragY = '0';
    dialog.style.removeProperty('--tool-drag-x');
    dialog.style.removeProperty('--tool-drag-y');
    dialog.style.transition = '';
    dialog.classList.remove('tool-dialog-dragged');
  }

  // 让工具弹窗可以通过标题栏拖动。
  function makeModalDraggable(modalEl) {
    if (!modalEl || modalEl.dataset.draggableReady === '1') return;

    const dialog = modalEl.querySelector('.tool-modal-dialog');
    const header = modalEl.querySelector('.modal-header');
    if (!dialog || !header) return;

    let isDragging = false;
    let startX = 0;
    let startY = 0;

    // 读取当前拖动偏移量。
    function getDragOffset() {
      return {
        x: Number(dialog.dataset.dragX || 0),
        y: Number(dialog.dataset.dragY || 0)
      };
    }

    // 写入当前拖动偏移量，并触发 CSS transform。
    function setDragOffset(x, y) {
      dialog.dataset.dragX = String(x);
      dialog.dataset.dragY = String(y);
      dialog.style.setProperty('--tool-drag-x', `${x}px`);
      dialog.style.setProperty('--tool-drag-y', `${y}px`);
      dialog.classList.add('tool-dialog-dragged');
    }

    // 停止拖动并移除 document 级鼠标事件。
    function stopDragging(event) {
      if (!isDragging) return;

      isDragging = false;
      dialog.style.transition = '';
      document.removeEventListener('mousemove', handleDragging);
      document.removeEventListener('mouseup', stopDragging);
      if (event) event.preventDefault();
    }

    // 根据鼠标位置实时更新弹窗偏移。
    function handleDragging(event) {
      if (!isDragging) return;

      const nextX = event.clientX - startX;
      const nextY = event.clientY - startY;
      setDragOffset(nextX, nextY);
      event.preventDefault();
    }

    // 只允许鼠标左键按住标题栏空白区域时开始拖动。
    header.addEventListener('mousedown', function(event) {
      if (event.button !== 0) return;
      if (event.target.closest('button, a, input, select, textarea')) return;

      const offset = getDragOffset();
      isDragging = true;
      startX = event.clientX - offset.x;
      startY = event.clientY - offset.y;
      dialog.style.transition = 'none';
      document.addEventListener('mousemove', handleDragging);
      document.addEventListener('mouseup', stopDragging);
      event.preventDefault();
    });
    // 每次打开前重置位置，避免弹窗停留在屏幕外。
    modalEl.addEventListener('show.bs.modal', function() {
      resetDialogPosition(modalEl);
    });
    // 关闭后也清理位置状态，保证下一次打开稳定。
    modalEl.addEventListener('hidden.bs.modal', function() {
      resetDialogPosition(modalEl);
    });

    modalEl.dataset.draggableReady = '1';
  }

  // 重置 Jc 拟合弹窗的默认值和基础 DOM。
  function resetJcFitModal() {
    setValue('jcToolOutputFilename', 'jc_fit');
    setValue('jcToolPlotTitle', '');
    setValue('jcToolJunctionShape', 'circle');
    setValue('jcToolIcUnit', 'uA');
    updateJcIcUnitHeader();
    hideError('jcToolError');
    renderJcFitSkeletonRows();
  }

  // 重置多 IV 绘图弹窗的默认值和基础 DOM。
  function resetMultiIvModal() {
    setValue('multiIvOutputFilename', 'multi_iv');
    setValue('multiIvPlotTitle', '');
    setChecked('multiIvShowLabels', true);
    setChecked('multiIvOffsetEnabled', false);
    hideError('multiIvToolError');
    renderMultiIvSkeletonList();
  }

  // 打开 Jc 拟合弹窗。
  function openJcFitModal() {
    if (!hasSelectedDataset()) {
      showDatasetRequiredMessage();
      updateToolButtonsState();
      return;
    }

    resetJcFitModal();
    if (jcFitModal) {
      jcFitModal.show();
    }
  }

  // 打开多 IV 绘图弹窗。
  function openMultiIvModal() {
    if (!hasSelectedDataset()) {
      showDatasetRequiredMessage();
      updateToolButtonsState();
      return;
    }

    resetMultiIvModal();
    if (multiIvModal) {
      multiIvModal.show();
    }
  }

  // 根据当前用户和数据集选择状态启用或禁用工具按钮。
  function updateToolButtonsState() {
    const disabled = !hasSelectedDataset();
    if (btnJcFitTool) btnJcFitTool.disabled = disabled;
    if (btnMultiIvTool) btnMultiIvTool.disabled = disabled;
  }

  // 安排多次按钮状态刷新，以覆盖数据集异步加载完成的时间差。
  function scheduleToolButtonsUpdate() {
    updateToolButtonsState();
    setTimeout(updateToolButtonsState, 300);
    setTimeout(updateToolButtonsState, 1000);
    startTemporaryStateSync();
  }

  // 短时间轮询按钮状态，避免用户切换后工具按钮状态滞后。
  function startTemporaryStateSync() {
    let tickCount = 0;
    if (stateSyncTimer) {
      clearInterval(stateSyncTimer);
    }

    // 只短时间刷新状态，避免长期轮询造成不必要开销。
    stateSyncTimer = setInterval(function() {
      updateToolButtonsState();
      tickCount += 1;
      if (tickCount >= 12) {
        clearInterval(stateSyncTimer);
        stateSyncTimer = null;
      }
    }, 500);
  }

  // 绑定用户、数据集和 Ic 单位变化事件。
  function bindSelectionEvents() {
    const userSelect = getElement('username');
    const datasetSelect = getElement('dataset');
    const jcIcUnitSelect = getElement('jcToolIcUnit');

    if (userSelect) {
      userSelect.addEventListener('change', scheduleToolButtonsUpdate);
    }
    if (datasetSelect) {
      datasetSelect.addEventListener('change', updateToolButtonsState);
    }
    if (jcIcUnitSelect) {
      jcIcUnitSelect.addEventListener('change', updateJcIcUnitHeader);
    }
  }

  // 初始化 Bootstrap 弹窗实例及弹窗相关增强行为。
  function initModals() {
    const jcModalEl = getElement('jcFitToolModal');
    const multiModalEl = getElement('multiIvToolModal');

    // Bootstrap 的 backdrop 挂在 body 下，弹窗也移动到 body 才能保证层级正确。
    moveModalToBody(jcModalEl);
    moveModalToBody(multiModalEl);
    protectToolModalBackdropEvents();

    if (window.bootstrap && window.bootstrap.Modal) {
      // static 遮罩避免用户误点弹窗外部导致参数丢失。
      const modalOptions = { backdrop: 'static', keyboard: false };
      if (jcModalEl) jcFitModal = new window.bootstrap.Modal(jcModalEl, modalOptions);
      if (multiModalEl) multiIvModal = new window.bootstrap.Modal(multiModalEl, modalOptions);
    }

    makeModalDraggable(jcModalEl);
    makeModalDraggable(multiModalEl);
  }

  // 初始化 web 绘图工具入口。
  function initWebTools() {
    if (initialized) return;

    btnJcFitTool = getElement('btnJcFitTool');
    btnMultiIvTool = getElement('btnMultiIvTool');

    if (!btnJcFitTool || !btnMultiIvTool) {
      return;
    }

    initModals();
    btnJcFitTool.addEventListener('click', openJcFitModal);
    btnMultiIvTool.addEventListener('click', openMultiIvModal);
    bindSelectionEvents();
    scheduleToolButtonsUpdate();
    initialized = true;
  }

  // 页面加载后延迟初始化，等待其他模块先完成基础 DOM 绑定。
  document.addEventListener('DOMContentLoaded', function() {
    setTimeout(initWebTools, 100);
  });

  window.webTools = {
    initWebTools,
    updateToolButtonsState,
    openJcFitModal,
    openMultiIvModal
  };
})();
