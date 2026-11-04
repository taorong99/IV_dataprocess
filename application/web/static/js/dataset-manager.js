// static/js/dataset-manager.js
/**
 * 数据集管理模块 - 处理用户和数据集的选择、创建、删除
 */

// 全局状态
let currentSelectedDataset = '';
let datasetSummaryTables = {};
let currentInputFileCount = 0;
let currentResultFileCount = 0;
let isAutoContinuingProcess = false;
let datasetLoadId = 0;
let datasetDisplayId = 0;

// DOM元素引用
let userSel, dsSel, fileList, plotImg, summaryImg, summaryContainer;
let btnNewUser, btnNewDataset, btnDeleteDataset, btnProcess;
let uploadedFileCountSpan, processedFileCountSpan;

const TOOL_RESULT_PREFIXES = ['_tool_jc_', '_tool_multi_iv_'];

function isToolResultFile(filename) {
  return TOOL_RESULT_PREFIXES.some(prefix => filename.startsWith(prefix));
}

function getToolDisplayName(filename) {
  for (const prefix of TOOL_RESULT_PREFIXES) {
    if (filename.startsWith(prefix)) {
      return filename.slice(prefix.length);
    }
  }
  return filename;
}

function showPngImage(fileUrl) {
  const ivChart = document.getElementById('ivChart');
  if (plotImg) {
    plotImg.style.display = 'block';
    plotImg.src = addCacheBustingParam(fileUrl);
  }
  if (ivChart) ivChart.style.display = 'none';
}

/**
 * 初始化数据集管理器
 */
function initDatasetManager(options = {}) {
  // 获取DOM元素
  userSel = options.userSel || document.getElementById('username');
  dsSel = options.dsSel || document.getElementById('dataset');
  fileList = options.fileList || document.getElementById('fileList');
  plotImg = options.plotImg || document.getElementById('plot');
  summaryImg = options.summaryImg || document.getElementById('summaryTable');
  summaryContainer = options.summaryContainer || document.getElementById('summaryContainer');
  btnNewUser = options.btnNewUser || document.getElementById('btnNewUser');
  btnNewDataset = options.btnNewDataset || document.getElementById('btnNewDataset');
  btnDeleteDataset = options.btnDeleteDataset || document.getElementById('btnDeleteDataset');
  btnProcess = options.btnProcess || document.getElementById('btnProcess');
  uploadedFileCountSpan = options.uploadedFileCountSpan || document.getElementById('uploadedFileCount');
  processedFileCountSpan = options.processedFileCountSpan || document.getElementById('processedFileCount');
  
  // 绑定事件
  if (userSel) userSel.addEventListener('change', handleUserChange);
  if (dsSel) dsSel.addEventListener('change', handleDatasetChange);
  if (btnNewUser) btnNewUser.addEventListener('click', handleNewUser);
  if (btnNewDataset) btnNewDataset.addEventListener('click', handleNewDataset);
  if (btnDeleteDataset) btnDeleteDataset.addEventListener('click', handleDeleteDataset);
  if (btnProcess) btnProcess.addEventListener('click', handleProcessDataset);
  
  // 初始化用户
  initUsers();
}

/**
 * 获取当前用户
 */
function getCurrentUser() {
  return userSel ? userSel.value : '';
}

/**
 * 获取当前数据集
 */
function getCurrentDataset() {
  return dsSel ? dsSel.value : '';
}

/**
 * 初始化用户列表
 */
async function initUsers() {
  try {
    clearProcessResult();
    const users = await getUsers();
    
    if (!userSel) return;
    
    userSel.innerHTML = '';
    
    users.forEach(u => {
      const opt = document.createElement('option');
      opt.value = u;
      opt.textContent = u;
      userSel.appendChild(opt);
    });
    
    // 使用storageManager获取要加载的用户
    let userToLoad;
    if (window.storageManager && window.storageManager.getValidUserToLoad) {
      userToLoad = window.storageManager.getValidUserToLoad(users);
    } else {
      // 降级：使用默认用户
      userToLoad = users.includes('默认用户') ? '默认用户' : (users[0] || '');
    }
    
    userSel.value = userToLoad;
    
    if (!userSel.value) {
      showProcessResult('没有可用用户，请先创建用户', false);
      if (dsSel) dsSel.disabled = true;
      return;
    }
    
    await loadDatasetsForUser(userSel.value);
  } catch (err) {
    showProcessResult(`加载用户失败：${err.message}`, false);
  }
}

/**
 * 为用户加载数据集
 */
async function loadDatasetsForUser(username, keepCurrentSelection = false) {
  const loadId = ++datasetLoadId;
  if (!keepCurrentSelection) window.fitSettings?.load('', '');
  try {
    clearProcessResult();
    const datasets = await getDatasets(username);
    if (loadId !== datasetLoadId || getCurrentUser() !== username) return;
    
    const decodedDatasets = datasets.map(ds => decodeDatasetName(ds));
    const reversedDatasets = [...decodedDatasets].reverse();
    const previousSelection = keepCurrentSelection && dsSel ? dsSel.value : '';
    
    if (!dsSel) return;
    
    dsSel.innerHTML = '';
    reversedDatasets.forEach(ds => {
      const opt = document.createElement('option');
      opt.value = ds;
      opt.textContent = ds;
      dsSel.appendChild(opt);
    });
    
    dsSel.disabled = Boolean(window.fitSettings?.isRunning());
    
    if (reversedDatasets.length > 0) {
      let datasetToSelect;
      if (keepCurrentSelection && previousSelection && reversedDatasets.includes(previousSelection)) {
        datasetToSelect = previousSelection;
      } else if (!keepCurrentSelection && window.storageManager && window.storageManager.getStoredDataset) {
        const storedDataset = window.storageManager.getStoredDataset();
        datasetToSelect = storedDataset && reversedDatasets.includes(storedDataset)
          ? storedDataset
          : reversedDatasets[0];
      } else {
        datasetToSelect = reversedDatasets[0];
      }
      
      dsSel.value = datasetToSelect;
      currentSelectedDataset = datasetToSelect;
      if (window.storageManager && window.storageManager.saveCurrentDataset) {
        window.storageManager.saveCurrentDataset(datasetToSelect);
      }
      if (btnDeleteDataset) btnDeleteDataset.style.display = 'block';
      await displayDataset(username, datasetToSelect);
    } else {
      dsSel.value = '';
      currentSelectedDataset = '';
      window.fitSettings?.load('', '');
      if (btnDeleteDataset) btnDeleteDataset.style.display = 'none';
      updateFileCounts(0, 0);
      if (fileList) fileList.innerHTML = '<div class="empty-message">该用户暂无数据集，请新建并上传。</div>';
      if (plotImg) plotImg.src = '';
      if (summaryImg) summaryImg.src = '';
      if (summaryContainer) summaryContainer.style.display = 'none';
      const plotContainerFirstDiv = document.querySelector('#plot-container > div:first-child');
      if (plotContainerFirstDiv) plotContainerFirstDiv.style.flex = '1';
    }
  } catch (err) {
    showProcessResult(`加载数据集失败：${err.message}`, false);
  }
}

/**
 * 显示数据集内容
 */
async function displayDataset(username, dataset, options = {}) {
  const displayId = ++datasetDisplayId;
  try {
    clearProcessResult();
    if (!dataset) return;
    const targetFilename = options.targetFilename || '';
    const targetStoredFilename = options.targetStoredFilename || '';
    const targetUrl = options.targetUrl ? options.targetUrl.split('?')[0] : '';
    
    const [historyData, inputFileCount] = await Promise.all([
      getHistory(username),
      getInputFileCount(username, dataset),
      window.fitSettings?.load(username, dataset)
    ]);
    if (displayId !== datasetDisplayId || getCurrentUser() !== username || getCurrentDataset() !== dataset) return;
    
    datasetSummaryTables = {};
    for (const dsKey in historyData) {
      datasetSummaryTables[dsKey] = {
        files: historyData[dsKey].files || [],
        summary_table: historyData[dsKey].summary_table || null,
        json_files: historyData[dsKey].json_files || {}
      };
    }
    
    const datasetData = datasetSummaryTables[dataset] || { files: [], summary_table: null };
    const resultFiles = datasetData.files || [];
    
    if (fileList) fileList.innerHTML = '';
    if (plotImg) plotImg.src = '';
    
    // 更新summary_table显示
    updateSummaryTable(dataset);
    
    const fitFilesCount = resultFiles.filter(url => {
      const decodedUrl = decodeURIComponent(url);
      // Check if it ends with _fit.png (ignoring query parameters)
      return decodedUrl.split('?')[0].endsWith('_fit.png');
    }).length;

    // 更新文件计数
    updateFileCounts(inputFileCount, fitFilesCount);
    
    if (resultFiles.length === 0 && inputFileCount === 0) {
      if (fileList) fileList.innerHTML = '<div class="empty-message">该数据集中暂无文件，请上传。</div>';
      if (window.webTools && window.webTools.updateToolButtonsState) {
        window.webTools.updateToolButtonsState();
      }
      return;
    }
    
    let targetFileViewerHandler = null;
    // 显示results中的文件
    resultFiles.forEach(fileUrl => {
      if (!fileList) return;
      
      const item = document.createElement('div');
      item.className = 'file-item';
      
      const thumb = document.createElement('img');
      thumb.className = 'thumb';
      thumb.src = addCacheBustingParam(fileUrl);
      const fullFileName = fileUrl.split('/').pop();
      const cleanFileName = fullFileName.split('?')[0];
      const decodedFileName = decodeURIComponent(cleanFileName);
      const isToolImage = isToolResultFile(decodedFileName);
      const displayFileName = getToolDisplayName(decodedFileName);
      thumb.alt = displayFileName;
      
      const btnShow = document.createElement('button');
      btnShow.className = 'btn btn-outline-secondary btn-sm';
      btnShow.textContent = displayFileName;
      btnShow.onclick = async () => { 
        // 绑定全局图表查看器处理器，根据当前图表模式进行图表渲染
        window.currentFileViewerHandler = async () => {
          if (window.CHART_MODE === 'echarts' && !isToolImage) {
            const ivChart = document.getElementById('ivChart');
            if (plotImg) plotImg.style.display = 'none';
            if (ivChart) ivChart.style.display = 'block';

            // 根据图片路径推导对应的JSON数据路径
            const decodedUrl = decodeURIComponent(cleanFileName);
            const jsonUrl = getChartJsonUrl(dataset, fileUrl);

            if (jsonUrl) {
              let jsonData = {};
              // 走客户端数据缓存管理器（内存 + Cache API + fallback 网络请求）
              try {
                jsonData = await window.ivChartCache.fetchWithCache(jsonUrl);
              } catch (e) {
                console.error('加载JSON数据失败:', e);
              }
              
              // 根据文件类型选择对应的渲染函数 (有无效数据交由ECharts管理器内部提示)
              if (decodedUrl.endsWith('_fit.png')) {
                renderIVChart(ivChart, jsonData);
              } else if (decodedUrl.endsWith('_Ic_spread.png')) {
                renderIcSpreadChart(ivChart, jsonData);
              }
            }
          } else {
            // PNG显示模式：直接加载对应的图片
            showPngImage(fileUrl);
          }
        };

        // 默认立即调用触发
        await window.currentFileViewerHandler();
      };
      
      const btnDelete = document.createElement('button');
      btnDelete.className = 'btn btn-danger btn-sm';
      btnDelete.disabled = Boolean(window.fitSettings?.isRunning());
      btnDelete.textContent = '删除';
      btnDelete.onclick = async () => {
        if (window.fitSettings?.isRunning()) return;
        if (isToolImage) {
          if (!confirm(`确定要删除工具图片 "${displayFileName}" 吗？`)) return;

          btnDelete.disabled = true;
          btnDelete.textContent = '删除中...';
          try {
            const res = await deleteToolResultFile(username, dataset, decodedFileName);
            if (res.success) {
              item.remove();
              if (plotImg && plotImg.src.includes(cleanFileName)) {
                plotImg.src = '';
              }
              await loadDatasetsForUser(username, true);
              showProcessResult(res.message, true);
            } else {
              showProcessResult(res.message || '删除失败', false);
            }
          } catch (err) {
            showProcessResult(`删除失败：${err.message}`, false);
          } finally {
            btnDelete.disabled = false;
            btnDelete.textContent = '删除';
          }
          return;
        }

        // 提取原始文件名
        let originalFilename = decodeURIComponent(cleanFileName);
        
        // 移除常见的图片后缀
        if (originalFilename.endsWith('_fit.png')) {
          originalFilename = originalFilename.replace('_fit.png', '.txt');
        } else if (originalFilename.endsWith('_Ic_spread.png')) {
          originalFilename = originalFilename.replace('_Ic_spread.png', '.txt');
        } else if (originalFilename.endsWith('_summary_table.png')) {
          originalFilename = originalFilename.replace('_summary_table.png', '.txt');
        } else if (originalFilename.endsWith('.png')) {
          originalFilename = originalFilename.replace('.png', '.txt');
        } else if (originalFilename.endsWith('.jpg')) {
          originalFilename = originalFilename.replace('.jpg', '.txt');
        } else if (originalFilename.endsWith('.jpeg')) {
          originalFilename = originalFilename.replace('.jpeg', '.txt');
        }
        
        if (!confirm(`确定要删除文件 "${decodeURIComponent(cleanFileName)}" 吗？\n对应的原始文件 "${originalFilename}" 也将被删除。`)) return;
        
        btnDelete.disabled = true;
        btnDelete.textContent = '删除中...';
        try {
          const res = await deleteFile(username, dataset, originalFilename);
          if (res.success) {
            item.remove();
            // 如果当前显示的图片是被删除的，清空显示
            if (plotImg && plotImg.src.includes(cleanFileName)) {
              plotImg.src = '';
            }
            await loadDatasetsForUser(username, true);
            showProcessResult(res.message, true);
          } else {
            showProcessResult(res.message || '删除失败', false);
          }
        } catch (err) {
          showProcessResult(`删除失败：${err.message}`, false);
        } finally {
          btnDelete.disabled = false;
          btnDelete.textContent = '删除';
        }
      };
      
      item.appendChild(thumb);
      item.appendChild(btnShow);
      item.appendChild(btnDelete);
      fileList.appendChild(item);

      const plainFileUrl = fileUrl.split('?')[0];
      // 后端有精确文件名或 URL 时优先精确匹配，避免同显示名图片误命中。
      const hasExactTarget = Boolean(targetStoredFilename || targetUrl);
      const isExactTarget = (
        (targetStoredFilename && decodedFileName === targetStoredFilename) ||
        (targetUrl && plainFileUrl === targetUrl)
      );
      const isTargetFile = isExactTarget || (
        !hasExactTarget && targetFilename && displayFileName === targetFilename
      );
      if (isTargetFile) {
        targetFileViewerHandler = btnShow.onclick;
      }
    });
    
    if (targetFileViewerHandler) {
      // 工具生成图片后优先显示目标结果，避免刷新后又跳回第一张图。
      await targetFileViewerHandler();
    } else if (resultFiles.length > 0) {
      // 没有指定目标时显示第一个文件的图像。
      const firstFileUrl = resultFiles[0];
      const decodedFirst = decodeURIComponent(firstFileUrl.split('/').pop().split('?')[0]);
      const isFirstToolImage = isToolResultFile(decodedFirst);
      
      window.currentFileViewerHandler = async () => {
        const ivChart = document.getElementById('ivChart');
        if (window.CHART_MODE === 'echarts' && !isFirstToolImage) {
          if (plotImg) plotImg.style.display = 'none';
          if (ivChart) ivChart.style.display = 'block';
          
          const jsonUrl = getChartJsonUrl(dataset, firstFileUrl);
          
          // 渲染图表
          if (jsonUrl) {
            let jsonData = {};
            try {
              jsonData = await window.ivChartCache.fetchWithCache(jsonUrl);
            } catch (e) {
              console.error('加载JSON失败:', e);
            }
            if (decodedFirst.endsWith('_fit.png')) {
              renderIVChart(ivChart, jsonData);
            } else if (decodedFirst.endsWith('_Ic_spread.png')) {
              renderIcSpreadChart(ivChart, jsonData);
            }
          }
        } else {
          showPngImage(firstFileUrl);
        }
      };

      await window.currentFileViewerHandler();
    }
    
    // 更新下载按钮状态
    if (window.downloadManager && window.downloadManager.updateDownloadButtonState) {
      window.downloadManager.updateDownloadButtonState();
    }
    if (window.webTools && window.webTools.updateToolButtonsState) {
      window.webTools.updateToolButtonsState();
    }

    await continuePendingProcessIfNeeded(username, dataset);
    
  } catch (err) {
    showProcessResult(`加载数据失败：${err.message}`, false);
  }
}

/**
 * 更新参数总结表显示
 */
function updateSummaryTable(dataset) {
  const datasetData = datasetSummaryTables[dataset] || {};
  const summaryUrl = datasetData.summary_table;
  
  if (!summaryImg || !summaryContainer) return;
  
  if (summaryUrl) {
    summaryImg.src = addCacheBustingParam(summaryUrl);
    summaryContainer.style.display = 'block';
    const plotContainerFirstDiv = document.querySelector('#plot-container > div:first-child');
    if (plotContainerFirstDiv) plotContainerFirstDiv.style.flex = '2';
  } else {
    summaryImg.src = '';
    summaryContainer.style.display = 'none';
    const plotContainerFirstDiv = document.querySelector('#plot-container > div:first-child');
    if (plotContainerFirstDiv) plotContainerFirstDiv.style.flex = '1';
  }
}

/**
 * 获取结果图片对应的 ECharts JSON 地址。
 */
function getChartJsonUrl(dataset, imageUrl) {
  if (!imageUrl) return '';

  const imageName = decodeURIComponent(imageUrl.split('?')[0].split('/').pop());
  const datasetData = datasetSummaryTables[dataset] || {};
  const datasetJsonFiles = datasetData.json_files || {};
  if (datasetJsonFiles[imageName]) {
    return datasetJsonFiles[imageName];
  }

  const baseUrl = imageUrl.split('?')[0];
  if (imageName.endsWith('_fit.png')) {
    return addCacheBustingParam(baseUrl.replace('_fit.png', '_fit.json'));
  }
  if (imageName.endsWith('_Ic_spread.png')) {
    return addCacheBustingParam(baseUrl.replace('_Ic_spread.png', '_Ic_spread.json'));
  }

  return '';
}

/**
 * 更新文件计数
 */
function updateFileCounts(inputCount, resultCount) {
  currentInputFileCount = inputCount;
  currentResultFileCount = resultCount;
  
  if (uploadedFileCountSpan) uploadedFileCountSpan.textContent = inputCount;
  if (processedFileCountSpan) processedFileCountSpan.textContent = resultCount;
  
  // 更新处理按钮状态
  if (window.fitSettings?.refreshControls) {
    window.fitSettings.refreshControls();
  } else if (btnProcess) {
    btnProcess.disabled = inputCount === 0 || (typeof isUploading !== 'undefined' && isUploading);
  }
  
  // 更新下载按钮状态
  if (window.downloadManager && window.downloadManager.updateDownloadButtonState) {
    window.downloadManager.updateDownloadButtonState();
  }
  if (window.webTools && window.webTools.updateToolButtonsState) {
    window.webTools.updateToolButtonsState();
  }
}

/**
 * 获取数据集摘要表
 */
function getDatasetSummaryTables() {
  return datasetSummaryTables;
}

/**
 * 获取文件计数
 */
function getFileCounts() {
  return {
    inputCount: currentInputFileCount,
    resultCount: currentResultFileCount
  };
}

/**
 * 保存当前界面位置，便于检测到 JS 更新并刷新页面后恢复。
 */
function saveCurrentSelection(username, dataset) {
  if (!window.storageManager) return;
  if (window.storageManager.saveCurrentUser && username) {
    window.storageManager.saveCurrentUser(username);
  }
  if (window.storageManager.saveCurrentDataset && dataset) {
    window.storageManager.saveCurrentDataset(dataset);
  }
}

/**
 * 执行拟合前检查本地 JS 是否已落后于服务器版本。
 * @returns {Promise<boolean>} 返回 true 表示已触发刷新，调用方应停止当前操作。
 */
async function reloadIfJsAssetsChanged(username, dataset, continueAfterReload = false) {
  if (!window.APP_JS_VERSIONS) return false;

  try {
    const response = await fetch(`/app-js-versions?_=${Date.now()}`, { cache: 'no-store' });
    if (!response.ok) {
      console.warn(`JS版本检查失败: HTTP ${response.status}`);
      return false;
    }

    const data = await response.json();
    const latestVersions = data.versions || {};
    const currentVersions = window.APP_JS_VERSIONS || {};
    const changed = Object.keys(latestVersions).some(
      filename => latestVersions[filename] !== currentVersions[filename]
    );

    if (!changed) return false;

    saveCurrentSelection(username, dataset);
    if (continueAfterReload && window.storageManager && window.storageManager.savePendingProcess) {
      window.storageManager.savePendingProcess(username, dataset);
    }
    showProcessResult('检测到页面脚本已更新，正在刷新后继续执行拟合...', true);
    setTimeout(() => {
      window.location.reload();
    }, 300);
    return true;
  } catch (error) {
    console.warn('JS版本检查失败:', error);
    return false;
  }
}

/**
 * 如果刷新前已有待继续执行的拟合任务，则在当前数据集恢复后自动继续。
 */
async function continuePendingProcessIfNeeded(username, dataset) {
  if (!window.storageManager || !window.storageManager.getPendingProcess || !window.storageManager.clearPendingProcess) {
    return;
  }

  const pendingProcess = window.storageManager.getPendingProcess();
  if (!pendingProcess) return;

  const expired = Date.now() - Number(pendingProcess.savedAt || 0) > 5 * 60 * 1000;
  if (expired) {
    window.storageManager.clearPendingProcess();
    return;
  }

  if (pendingProcess.username !== username || pendingProcess.dataset !== dataset) {
    return;
  }

  window.storageManager.clearPendingProcess();
  if (pendingProcess.settings) {
    showProcessResult('旧版续拟合任务包含临时设置，请先保存分析设置后重新执行拟合', false);
    return;
  }
  isAutoContinuingProcess = true;
  showProcessResult('页面已更新，正在继续执行拟合...', true);
  try {
    await handleProcessDataset();
  } finally {
    isAutoContinuingProcess = false;
  }
}

/**
 * 事件处理函数
 */
async function handleUserChange() {
  if (window.fitSettings?.isRunning()) return;
  if (userSel) {
    await loadDatasetsForUser(userSel.value);
  }
}

async function handleDatasetChange() {
  if (window.fitSettings?.isRunning()) return;
  const username = userSel ? userSel.value : '';
  const ds = dsSel ? dsSel.value : '';
  if (!ds) return;
  currentSelectedDataset = ds;
  saveCurrentSelection(username, ds);
  await displayDataset(username, ds);
}

async function handleNewUser() {
  const newUser = prompt('请输入新用户名：');
  if (!newUser) return;
  
  try {
    const res = await createUser(newUser);
    if (res.success) {
      await initUsers();
      if (userSel) userSel.value = newUser;
      await loadDatasetsForUser(newUser);
      showProcessResult(`用户 "${newUser}" 创建成功`, true);
    } else {
      showProcessResult(res.message || '创建用户失败', false);
    }
  } catch (err) {
    showProcessResult(`创建用户失败：${err.message}`, false);
  }
}

async function handleNewDataset() {
  const username = userSel ? userSel.value : '';
  if (!username) {
    showProcessResult('请先选择用户', false);
    return;
  }
  
  const newDs = prompt('请输入新数据集名称：\n注意：不能包含 % 号');
  if (!newDs) return;
  
  if (newDs.includes('%')) {
    showProcessResult('数据集名称不能包含 % 号', false);
    return;
  }
  
  try {
    const res = await createDataset(username, newDs);
    if (res.success) {
      await loadDatasetsForUser(username);
      if (dsSel) dsSel.value = newDs;
      await displayDataset(username, newDs);
      showProcessResult(`数据集 "${newDs}" 创建成功`, true);
    } else {
      showProcessResult(res.message || '创建数据集失败', false);
    }
  } catch (err) {
    showProcessResult(`创建数据集失败：${err.message}`, false);
  }
}

async function handleDeleteDataset() {
  if (window.fitSettings?.isRunning()) return;
  const username = userSel ? userSel.value : '';
  const dataset = dsSel ? dsSel.value : '';
  
  if (!username || !dataset) {
    showProcessResult('请先选择要删除的数据集', false);
    return;
  }
  
  if (!confirm(`确定要删除数据集 "${dataset}" 吗？此操作将删除该数据集中的所有文件，且不可恢复！`)) {
    return;
  }
  
  try {
    const res = await deleteDataset(username, dataset);
    
    if (res.success) {
      await loadDatasetsForUser(username);
      showProcessResult(`数据集 "${dataset}" 已删除`, false);
    } else {
      showProcessResult(res.message || '删除数据集失败', false);
    }
  } catch (err) {
    showProcessResult(`删除数据集失败：${err.message}`, false);
  }
}

async function handleProcessDataset() {
  if (window.fitSettings?.isBusy() || (typeof isUploading !== 'undefined' && isUploading)) return;
  if (window.fitSettings?.hasUnsavedChanges()) {
    showProcessResult('请先保存分析设置，再执行拟合', false);
    return;
  }
  const username = userSel ? userSel.value : '';
  const dataset = dsSel ? dsSel.value : '';
  
  if (!username || !dataset) {
    showProcessResult('请先选择用户和数据集', false);
    return;
  }
  
  if (currentInputFileCount === 0) {
    showProcessResult('该数据集没有需要处理的文件', false);
    return;
  }
  
  let started = false;
  try {
    clearProcessResult();
    window.fitSettings.setRunning(true);
    started = true;

    const didReload = await reloadIfJsAssetsChanged(username, dataset, !isAutoContinuingProcess);
    if (didReload) return;

    if (btnProcess) {
      btnProcess.disabled = true;
      btnProcess.textContent = '处理中...';
    }
    
    let mode = 'png';
    if (typeof window.CHART_MODE !== 'undefined') {
      mode = window.CHART_MODE;
    }
    
    const result = await processDatasetData(username, dataset, mode);
    window.fitSettings.applyResult(result);
    console.log('API 返回结果:', result);
    
    if (result.success) {
      const successMsg = `成功处理 ${result.processed} 个文件`;
      const errorMsg = result.errors > 0 ? `，${result.errors} 个文件处理失败` : '';
      showProcessResult(successMsg + errorMsg, true);
      
      // 执行拟合成功后存储当前用户
      saveCurrentSelection(username, dataset);
      
      // 处理成功后重新加载数据集
      await loadDatasetsForUser(username, true);
      showProcessResult(successMsg + errorMsg, result.fit_state === 'fitted');
      
    } else {
      showProcessResult(result.message || '处理失败：没有找到可处理的文件', false);
    }
  } catch (err) {
    if (started) window.fitSettings.applyResult({ success: false, message: err.message });
    showProcessResult(`处理失败：${err.message}`, false);
    console.error('处理失败:', err);
  } finally {
    if (started) window.fitSettings.setRunning(false);
    if (btnProcess) {
      btnProcess.textContent = '执行拟合';
    }
  }
}

// 在页面加载完成后初始化
document.addEventListener('DOMContentLoaded', function() {
  // 延迟初始化，确保DOM完全加载
  setTimeout(() => {
    if (document.getElementById('username')) {
      initDatasetManager();
    }
  }, 100);
});

// 暴露给全局使用
window.datasetManager = {
  initUsers,
  loadDatasetsForUser,
  displayDataset,
  getCurrentUser: function() {
    return userSel ? userSel.value : '';
  },
  getCurrentDataset: function() {
    return dsSel ? dsSel.value : '';
  },
  getDatasetSummaryTables: function() {
    return datasetSummaryTables;
  },
  getFileCounts: function() {
    return {
      inputCount: currentInputFileCount,
      resultCount: currentResultFileCount
    };
  },
  updateFileCounts
};
