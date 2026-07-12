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
  let isJcSubmitting = false;
  let isMultiIvSubmitting = false;
  const TOOL_MODAL_IDS = ['jcFitToolModal', 'multiIvToolModal'];
  const TOOL_OUTPUT_INVALID_CHARS = '<>:"/\\|?*';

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

  // 显示指定弹窗内的错误提示。
  function showError(id, message) {
    const errorEl = getElement(id);
    if (!errorEl) return;
    errorEl.textContent = message || '';
    errorEl.style.display = message ? 'block' : 'none';
  }

  // 隐藏指定弹窗内的 warning 提示。
  function hideWarning(id) {
    const warningEl = getElement(id);
    if (!warningEl) return;
    warningEl.textContent = '';
    warningEl.style.display = 'none';
  }

  // 显示指定弹窗内的 warning 提示。
  function showWarning(id, message) {
    const warningEl = getElement(id);
    if (!warningEl) return;
    warningEl.textContent = message || '';
    warningEl.style.display = message ? 'block' : 'none';
  }

  // 提示用户先选择用户和数据集。
  function showDatasetRequiredMessage() {
    if (window.showProcessResult) {
      window.showProcessResult('请先选择用户和数据集', false);
    }
  }

  // 校验工具输出文件名主体，后端会自动补充 .png。
  function validateToolOutputFilename(filename) {
    const value = (filename || '').trim();
    if (!value) return '输出文件名不能为空';
    if (value.includes('.')) return '输出文件名不能包含点号，后台会自动补充 .png';
    if (/[\x00-\x1F\x7F]/.test(value)) return '输出文件名不能包含控制字符';

    const invalidChar = Array.from(value).find(char => TOOL_OUTPUT_INVALID_CHARS.includes(char));
    if (invalidChar) return `输出文件名包含非法字符: ${invalidChar}`;
    return '';
  }

  // 将输入文本解析为正数。
  function parsePositiveNumberText(text, fieldName) {
    const valueText = (text || '').trim();
    const value = Number(valueText);
    if (!valueText || !Number.isFinite(value) || value <= 0) {
      return {
        value: null,
        error: `${fieldName}必须是正数`
      };
    }
    return {
      value,
      error: ''
    };
  }

  // 用较短文本显示预填 Ic 数值，避免输入框内出现过长小数。
  function formatPrefillNumber(value) {
    const numberValue = Number(value);
    if (!Number.isFinite(numberValue)) return '';
    return Number.parseFloat(numberValue.toPrecision(8)).toString();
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
  function createTextInput(value = '', placeholder = '') {
    const input = document.createElement('input');
    input.className = 'form-control form-control-sm';
    input.type = 'text';
    input.inputMode = 'decimal';
    input.value = value;
    input.placeholder = placeholder;
    input.addEventListener('input', validateJcFitForm);
    return input;
  }

  // 更新 Jc 表格删除按钮状态，确保至少保留一行。
  function updateJcDeleteButtons() {
    const tbody = getElement('jcFitRows');
    if (!tbody) return;

    const rows = Array.from(tbody.querySelectorAll('tr'));
    rows.forEach(function(row) {
      const removeButton = row.querySelector('.jc-row-remove');
      if (removeButton) removeButton.disabled = rows.length <= 1;
    });
  }

  // 新增一行 Jc 拟合参数输入。
  function appendJcFitRow(sizeValue = '', icValue = '') {
    const tbody = getElement('jcFitRows');
    if (!tbody) return;

    const tr = document.createElement('tr');

    const sizeCell = document.createElement('td');
    sizeCell.appendChild(createTextInput(sizeValue, '尺寸'));

    const icCell = document.createElement('td');
    icCell.appendChild(createTextInput(icValue, 'Ic'));

    const actionCell = document.createElement('td');
    actionCell.className = 'text-end';
    const removeButton = document.createElement('button');
    removeButton.className = 'btn btn-outline-secondary btn-sm jc-row-remove';
    removeButton.type = 'button';
    removeButton.textContent = '删除';
    removeButton.addEventListener('click', function() {
      tr.remove();
      updateJcDeleteButtons();
      validateJcFitForm();
    });
    actionCell.appendChild(removeButton);

    tr.append(sizeCell, icCell, actionCell);
    tbody.appendChild(tr);
    updateJcDeleteButtons();
  }

  // 渲染 Jc 拟合弹窗的表格行。
  function renderJcFitRows(rows) {
    const tbody = getElement('jcFitRows');
    if (!tbody) return;

    tbody.innerHTML = '';
    const normalizedRows = rows && rows.length ? rows : Array.from({ length: 5 }, () => ({ size: '', ic: '' }));
    normalizedRows.forEach(function(row) {
      appendJcFitRow(row.size || '', row.ic || '');
    });
    validateJcFitForm();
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

  // 渲染多 IV 绘图弹窗的文件加载状态。
  function renderMultiIvLoadingState() {
    const fileList = getElement('multiIvFileList');
    if (!fileList) return;

    fileList.innerHTML = '';
    const loadingState = document.createElement('div');
    loadingState.className = 'tool-empty-state';
    loadingState.textContent = '正在读取当前数据集文件...';
    fileList.appendChild(loadingState);
  }

  // 获取多 IV 绘图弹窗中的所有文件复选框。
  function getMultiIvFileCheckboxes() {
    return Array.from(getElement('multiIvFileList')?.querySelectorAll('.multi-iv-file-checkbox') || []);
  }

  // 更新多 IV 文件选择数量提示。
  function updateMultiIvSelectionSummary() {
    const fileList = getElement('multiIvFileList');
    const summary = fileList?.querySelector('.multi-iv-selected-count');
    if (!summary) return;

    const checkboxes = getMultiIvFileCheckboxes();
    const selectedCount = checkboxes.filter(checkbox => checkbox.checked).length;
    summary.textContent = `${selectedCount}/${checkboxes.length} 已选`;
  }

  // 批量设置多 IV 文件选择状态。
  function setMultiIvFileSelection(checked) {
    getMultiIvFileCheckboxes().forEach(function(checkbox) {
      checkbox.checked = checked;
    });
    validateMultiIvForm();
  }

  // 创建多 IV 绘图文件选择项。
  function createMultiIvFileOption(filename) {
    const label = document.createElement('label');
    label.className = 'tool-file-option';

    const checkbox = document.createElement('input');
    checkbox.className = 'form-check-input multi-iv-file-checkbox';
    checkbox.type = 'checkbox';
    checkbox.value = filename;
    checkbox.checked = true;
    checkbox.addEventListener('change', validateMultiIvForm);

    const text = document.createElement('span');
    text.className = 'tool-file-name';
    text.title = filename;
    text.textContent = filename;

    label.append(checkbox, text);
    return label;
  }

  // 渲染多 IV 绘图弹窗的文件复选框列表。
  function renderMultiIvFileList(files) {
    const fileList = getElement('multiIvFileList');
    if (!fileList) return;

    const normalizedFiles = Array.isArray(files)
      ? files.filter(filename => typeof filename === 'string' && filename)
      : [];
    fileList.innerHTML = '';

    if (normalizedFiles.length === 0) {
      const emptyState = document.createElement('div');
      emptyState.className = 'tool-empty-state';
      emptyState.textContent = '当前数据集没有可绘制的原始文件';
      fileList.appendChild(emptyState);
      validateMultiIvForm();
      return;
    }

    const actions = document.createElement('div');
    actions.className = 'tool-file-list-actions';

    const selectedCount = document.createElement('span');
    selectedCount.className = 'multi-iv-selected-count';

    const actionButtons = document.createElement('div');
    actionButtons.className = 'tool-file-action-buttons';

    const selectAllButton = document.createElement('button');
    selectAllButton.className = 'btn btn-outline-secondary btn-sm tool-small-action';
    selectAllButton.type = 'button';
    selectAllButton.textContent = '全选';
    selectAllButton.addEventListener('click', function() {
      setMultiIvFileSelection(true);
    });

    const clearButton = document.createElement('button');
    clearButton.className = 'btn btn-outline-secondary btn-sm tool-small-action';
    clearButton.type = 'button';
    clearButton.textContent = '清空';
    clearButton.addEventListener('click', function() {
      setMultiIvFileSelection(false);
    });

    actionButtons.append(selectAllButton, clearButton);
    actions.append(selectedCount, actionButtons);

    const options = document.createElement('div');
    options.className = 'tool-file-options';
    normalizedFiles.forEach(function(filename) {
      options.appendChild(createMultiIvFileOption(filename));
    });

    fileList.append(actions, options);
    validateMultiIvForm();
  }

  // 读取并校验 Jc 拟合表单，返回可直接提交给后端的参数。
  function getJcFitFormData() {
    const outputFilename = (getElement('jcToolOutputFilename')?.value || '').trim();
    const title = (getElement('jcToolPlotTitle')?.value || '').trim();
    const junctionShape = getElement('jcToolJunctionShape')?.value || 'circle';
    const icUnit = getElement('jcToolIcUnit')?.value || 'uA';
    const filenameError = validateToolOutputFilename(outputFilename);
    if (filenameError) {
      return {
        valid: false,
        error: filenameError
      };
    }

    const sizes = [];
    const icValues = [];
    const rows = Array.from(getElement('jcFitRows')?.querySelectorAll('tr') || []);
    for (let index = 0; index < rows.length; index += 1) {
      const inputs = rows[index].querySelectorAll('input');
      const sizeText = (inputs[0]?.value || '').trim();
      const icText = (inputs[1]?.value || '').trim();

      if (!sizeText && !icText) continue;
      if (!sizeText || !icText) {
        return {
          valid: false,
          error: `第 ${index + 1} 行：结尺寸和 Ic 必须同时填写`
        };
      }

      const sizeResult = parsePositiveNumberText(sizeText, `第 ${index + 1} 行结尺寸`);
      if (sizeResult.error) {
        return {
          valid: false,
          error: sizeResult.error
        };
      }

      const icResult = parsePositiveNumberText(icText, `第 ${index + 1} 行 Ic`);
      if (icResult.error) {
        return {
          valid: false,
          error: icResult.error
        };
      }

      sizes.push(sizeResult.value);
      icValues.push(icResult.value);
    }

    if (sizes.length < 2) {
      return {
        valid: false,
        error: 'Jc 拟合至少需要 2 组有效数据'
      };
    }

    return {
      valid: true,
      outputFilename,
      title,
      junctionShape,
      icUnit,
      sizes,
      icValues
    };
  }

  // 即时校验 Jc 拟合表单并更新生成按钮状态。
  function validateJcFitForm() {
    const result = getJcFitFormData();
    const submitButton = getElement('btnSubmitJcFitTool');
    showError('jcToolError', result.valid ? '' : result.error);
    if (submitButton) submitButton.disabled = !result.valid;
    return result;
  }

  // 读取并校验多 IV 绘图表单，返回可直接提交给后端的参数。
  function getMultiIvFormData() {
    const outputFilename = (getElement('multiIvOutputFilename')?.value || '').trim();
    const title = (getElement('multiIvPlotTitle')?.value || '').trim();
    const filenameError = validateToolOutputFilename(outputFilename);
    if (filenameError) {
      return {
        valid: false,
        error: filenameError
      };
    }

    const filenames = getMultiIvFileCheckboxes()
      .filter(checkbox => checkbox.checked)
      .map(checkbox => checkbox.value);
    if (filenames.length === 0) {
      return {
        valid: false,
        error: '多曲线绘图至少需要选择 1 个原始文件'
      };
    }

    return {
      valid: true,
      outputFilename,
      title,
      filenames,
      showLabels: Boolean(getElement('multiIvShowLabels')?.checked),
      offsetEnabled: Boolean(getElement('multiIvOffsetEnabled')?.checked)
    };
  }

  // 即时校验多 IV 绘图表单并更新生成按钮状态。
  function validateMultiIvForm() {
    const result = getMultiIvFormData();
    const submitButton = getElement('btnSubmitMultiIvTool');
    updateMultiIvSelectionSummary();
    showError('multiIvToolError', result.valid ? '' : result.error);
    if (submitButton) submitButton.disabled = !result.valid;
    return result;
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

  // 根据后端预填结果刷新 Jc 表格。
  function applyJcFitPrefill(prefillData) {
    const icValues = Array.isArray(prefillData.ic_values) ? prefillData.ic_values : [];
    const icUnit = prefillData.ic_unit || 'uA';
    const warnings = Array.isArray(prefillData.warnings) ? prefillData.warnings : [];

    setValue('jcToolIcUnit', icUnit);
    updateJcIcUnitHeader();
    if (warnings.length > 0) {
      showWarning('jcToolWarning', warnings.join('\n'));
    }

    if (icValues.length > 0) {
      renderJcFitRows(icValues.map(function(value) {
        return {
          size: '',
          ic: formatPrefillNumber(value)
        };
      }));
    } else {
      renderJcFitRows();
    }
  }

  // 加载 Jc 拟合弹窗的 Ic 预填数据。
  async function loadJcFitPrefill(username, dataset) {
    try {
      const prefillData = await getJcFitPrefill(username, dataset);
      if (!prefillData.success) {
        validateJcFitForm();
        showError('jcToolError', prefillData.message || '读取 Ic 预填数据失败');
        return;
      }
      applyJcFitPrefill(prefillData);
    } catch (error) {
      validateJcFitForm();
      showError('jcToolError', `读取 Ic 预填数据失败：${error.message}`);
    }
  }

  // 加载多 IV 绘图弹窗的当前数据集原始文件列表。
  async function loadMultiIvInputFiles(username, dataset) {
    renderMultiIvLoadingState();

    try {
      const inputFilesData = await getToolInputFiles(username, dataset);
      if (username !== getCurrentUser() || dataset !== getCurrentDataset()) {
        return;
      }
      if (!inputFilesData.success) {
        renderMultiIvFileList([]);
        showError('multiIvToolError', inputFilesData.message || '读取原始文件列表失败');
        return;
      }
      renderMultiIvFileList(inputFilesData.files || []);
    } catch (error) {
      if (username !== getCurrentUser() || dataset !== getCurrentDataset()) {
        return;
      }
      renderMultiIvFileList([]);
      showError('multiIvToolError', `读取原始文件列表失败：${error.message}`);
    }
  }

  // 重置 Jc 拟合弹窗的默认值和基础 DOM。
  function resetJcFitModal() {
    setValue('jcToolOutputFilename', 'jc_fit');
    setValue('jcToolPlotTitle', '');
    setValue('jcToolJunctionShape', 'circle');
    setValue('jcToolIcUnit', 'uA');
    updateJcIcUnitHeader();
    hideWarning('jcToolWarning');
    hideError('jcToolError');
    renderJcFitRows();
    const addButton = getElement('btnAddJcRow');
    if (addButton) addButton.disabled = false;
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

  // 刷新当前数据集结果列表。
  async function refreshCurrentDataset(username, dataset, target = {}) {
    if (window.datasetManager && window.datasetManager.displayDataset) {
      await window.datasetManager.displayDataset(username, dataset, target);
    }
  }

  // 设置 Jc 提交按钮的加载状态。
  function setJcSubmitLoading(isLoading) {
    const submitButton = getElement('btnSubmitJcFitTool');
    if (!submitButton) return;
    submitButton.textContent = isLoading ? '生成中...' : '生成图片';
    submitButton.disabled = isLoading || !getJcFitFormData().valid;
  }

  // 组装 Jc 拟合提交给后端的请求参数。
  function buildJcFitPayload(formData, overwrite = false) {
    return {
      username: getCurrentUser(),
      dataset: getCurrentDataset(),
      output_filename: formData.outputFilename,
      title: formData.title,
      junction_shape: formData.junctionShape,
      ic_unit: formData.icUnit,
      sizes_um: formData.sizes,
      ic_values: formData.icValues,
      overwrite
    };
  }

  // 调用后端生成 Jc 拟合图片。
  async function submitJcFitPayload(formData, overwrite = false) {
    return await createJcFitPlot(buildJcFitPayload(formData, overwrite));
  }

  // 设置多 IV 提交按钮的加载状态。
  function setMultiIvSubmitLoading(isLoading) {
    const submitButton = getElement('btnSubmitMultiIvTool');
    if (!submitButton) return;
    submitButton.textContent = isLoading ? '生成中...' : '生成图片';
    submitButton.disabled = isLoading || !getMultiIvFormData().valid;
  }

  // 组装多 IV 绘图提交给后端的请求参数。
  function buildMultiIvPayload(formData, overwrite = false) {
    return {
      username: getCurrentUser(),
      dataset: getCurrentDataset(),
      output_filename: formData.outputFilename,
      title: formData.title,
      filenames: formData.filenames,
      show_labels: formData.showLabels,
      offset_enabled: formData.offsetEnabled,
      overwrite
    };
  }

  // 调用后端生成多 IV 曲线绘图图片。
  async function submitMultiIvPayload(formData, overwrite = false) {
    return await createMultiIvPlot(buildMultiIvPayload(formData, overwrite));
  }

  // 处理 Jc 生成成功后的弹窗关闭和数据集刷新。
  async function handleJcFitSuccess(result) {
    const username = getCurrentUser();
    const dataset = getCurrentDataset();
    if (jcFitModal) jcFitModal.hide();
    // 刷新后直接定位到本次生成的工具图片，而不是回到结果列表第一张图。
    await refreshCurrentDataset(username, dataset, {
      targetFilename: result.filename || '',
      targetStoredFilename: result.stored_filename || '',
      targetUrl: result.img_url || ''
    });
    if (window.showProcessResult) {
      window.showProcessResult(`Jc 拟合图片已生成：${result.filename || 'jc_fit.png'}`, true);
    }
  }

  // 处理 Jc 拟合弹窗的生成图片按钮点击。
  async function handleJcFitSubmit() {
    if (isJcSubmitting) return;

    const formData = validateJcFitForm();
    if (!formData.valid) return;

    isJcSubmitting = true;
    setJcSubmitLoading(true);
    try {
      const checkResult = await checkToolOutputFile(
        getCurrentUser(),
        getCurrentDataset(),
        formData.outputFilename
      );
      if (!checkResult.success) {
        showError('jcToolError', checkResult.message || '检查同名图片失败');
        return;
      }

      let overwrite = false;
      if (checkResult.exists) {
        overwrite = confirm(`图片 ${checkResult.filename || formData.outputFilename + '.png'} 已存在，是否覆盖？`);
        if (!overwrite) return;
      }

      let result = await submitJcFitPayload(formData, overwrite);
      if (result.conflict && !overwrite) {
        overwrite = confirm(`图片 ${result.filename || formData.outputFilename + '.png'} 已存在，是否覆盖？`);
        if (!overwrite) return;
        result = await submitJcFitPayload(formData, true);
      }

      if (!result.success) {
        showError('jcToolError', result.message || 'Jc 拟合图片生成失败');
        return;
      }

      await handleJcFitSuccess(result);
    } catch (error) {
      showError('jcToolError', `Jc 拟合图片生成失败：${error.message}`);
    } finally {
      isJcSubmitting = false;
      setJcSubmitLoading(false);
    }
  }

  // 处理多 IV 绘图生成成功后的弹窗关闭和数据集刷新。
  async function handleMultiIvSuccess(result) {
    const username = getCurrentUser();
    const dataset = getCurrentDataset();
    if (multiIvModal) multiIvModal.hide();
    // 刷新后直接定位到本次生成的工具图片。
    await refreshCurrentDataset(username, dataset, {
      targetFilename: result.filename || '',
      targetStoredFilename: result.stored_filename || '',
      targetUrl: result.img_url || ''
    });
    if (window.showProcessResult) {
      window.showProcessResult(`多曲线绘图图片已生成：${result.filename || 'multi_iv.png'}`, true);
    }
  }

  // 处理多 IV 绘图弹窗的生成图片按钮点击。
  async function handleMultiIvSubmit() {
    if (isMultiIvSubmitting) return;

    const formData = validateMultiIvForm();
    if (!formData.valid) return;

    isMultiIvSubmitting = true;
    setMultiIvSubmitLoading(true);
    try {
      const checkResult = await checkToolOutputFile(
        getCurrentUser(),
        getCurrentDataset(),
        formData.outputFilename
      );
      if (!checkResult.success) {
        showError('multiIvToolError', checkResult.message || '检查同名图片失败');
        return;
      }

      let overwrite = false;
      if (checkResult.exists) {
        overwrite = confirm(`图片 ${checkResult.filename || formData.outputFilename + '.png'} 已存在，是否覆盖？`);
        if (!overwrite) return;
      }

      let result = await submitMultiIvPayload(formData, overwrite);
      if (result.conflict && !overwrite) {
        overwrite = confirm(`图片 ${result.filename || formData.outputFilename + '.png'} 已存在，是否覆盖？`);
        if (!overwrite) return;
        result = await submitMultiIvPayload(formData, true);
      }

      if (!result.success) {
        showError('multiIvToolError', result.message || '多曲线绘图图片生成失败');
        return;
      }

      await handleMultiIvSuccess(result);
    } catch (error) {
      showError('multiIvToolError', `多曲线绘图图片生成失败：${error.message}`);
    } finally {
      isMultiIvSubmitting = false;
      setMultiIvSubmitLoading(false);
    }
  }

  // 打开 Jc 拟合弹窗。
  async function openJcFitModal() {
    if (!hasSelectedDataset()) {
      showDatasetRequiredMessage();
      updateToolButtonsState();
      return;
    }

    resetJcFitModal();
    if (jcFitModal) {
      jcFitModal.show();
    }
    await loadJcFitPrefill(getCurrentUser(), getCurrentDataset());
  }

  // 打开多 IV 绘图弹窗。
  async function openMultiIvModal() {
    if (!hasSelectedDataset()) {
      showDatasetRequiredMessage();
      updateToolButtonsState();
      return;
    }

    resetMultiIvModal();
    if (multiIvModal) {
      multiIvModal.show();
    }
    await loadMultiIvInputFiles(getCurrentUser(), getCurrentDataset());
  }

  // 根据当前用户和数据集选择状态启用或禁用工具按钮。
  function updateToolButtonsState() {
    const hasDataset = hasSelectedDataset();
    const fileCounts = window.datasetManager && window.datasetManager.getFileCounts
      ? window.datasetManager.getFileCounts()
      : { inputCount: 0 };
    const hasInputFiles = Number(fileCounts.inputCount || 0) > 0;

    // Jc 可以完全手动输入，只要求当前选中了数据集；多 IV 绘图必须依赖数据集内的原始文件。
    if (btnJcFitTool) btnJcFitTool.disabled = !hasDataset;
    if (btnMultiIvTool) btnMultiIvTool.disabled = !hasDataset || !hasInputFiles;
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

  // 绑定用户和数据集变化事件。
  function bindSelectionEvents() {
    const userSelect = getElement('username');
    const datasetSelect = getElement('dataset');

    if (userSelect) {
      userSelect.addEventListener('change', scheduleToolButtonsUpdate);
    }
    if (datasetSelect) {
      datasetSelect.addEventListener('change', updateToolButtonsState);
    }
  }

  // 绑定 Jc 拟合弹窗内部控件事件。
  function bindJcFitEvents() {
    const outputFilenameInput = getElement('jcToolOutputFilename');
    const jcIcUnitSelect = getElement('jcToolIcUnit');
    const addButton = getElement('btnAddJcRow');
    const submitButton = getElement('btnSubmitJcFitTool');

    if (outputFilenameInput) {
      outputFilenameInput.addEventListener('input', validateJcFitForm);
    }
    if (jcIcUnitSelect) {
      jcIcUnitSelect.addEventListener('change', function() {
        updateJcIcUnitHeader();
        validateJcFitForm();
      });
    }
    if (addButton) {
      addButton.addEventListener('click', function() {
        appendJcFitRow();
        validateJcFitForm();
      });
    }
    if (submitButton) {
      submitButton.addEventListener('click', handleJcFitSubmit);
    }
  }

  // 绑定多 IV 绘图弹窗内部控件事件。
  function bindMultiIvEvents() {
    const outputFilenameInput = getElement('multiIvOutputFilename');
    const showLabelsInput = getElement('multiIvShowLabels');
    const offsetInput = getElement('multiIvOffsetEnabled');
    const submitButton = getElement('btnSubmitMultiIvTool');

    if (outputFilenameInput) {
      outputFilenameInput.addEventListener('input', validateMultiIvForm);
    }
    if (showLabelsInput) {
      showLabelsInput.addEventListener('change', validateMultiIvForm);
    }
    if (offsetInput) {
      offsetInput.addEventListener('change', validateMultiIvForm);
    }
    if (submitButton) {
      submitButton.addEventListener('click', handleMultiIvSubmit);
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
    bindJcFitEvents();
    bindMultiIvEvents();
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
