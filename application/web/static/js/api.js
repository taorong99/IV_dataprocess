// static/js/api.js
/**
 * API调用模块 - 封装所有后端请求
 */

// 全局配置
const API_BASE = ''; // 使用相对路径

// 通用的fetch包装函数
async function fetchJSON(url, options = {}) {
  try {
    // 为GET请求添加时间戳防止缓存
    let finalUrl = url;
    if (!options.method || options.method === 'GET') {
      const separator = url.includes('?') ? '&' : '?';
      finalUrl = `${url}${separator}_=${Date.now()}`;
    }
    
    const resp = await fetch(finalUrl, options);
    if (!resp.ok) {
      const data = await resp.json().catch(() => ({}));
      throw new Error(data.message || `HTTP ${resp.status} fetching ${finalUrl}`);
    }
    return await resp.json();
  } catch (err) {
    console.error(`请求失败 ${url}:`, err);
    throw err;
  }
}

// 用户相关API
async function getUsers() {
  return await fetchJSON(`${API_BASE}/users`);
}

async function createUser(username) {
  const fd = new FormData();
  fd.append('username', username);
  return await fetchJSON(`${API_BASE}/users/create`, { 
    method: 'POST', 
    body: fd 
  });
}

// 数据集相关API
async function getDatasets(username) {
  const encodedUsername = encodeURIComponent(username);
  return await fetchJSON(`${API_BASE}/datasets?username=${encodedUsername}`);
}

async function createDataset(username, dataset) {
  const fd = new FormData();
  fd.append('username', username);
  fd.append('dataset', dataset);
  return await fetchJSON(`${API_BASE}/datasets/create`, { 
    method: 'POST', 
    body: fd 
  });
}

async function deleteDataset(username, dataset) {
  const fd = new FormData();
  fd.append('username', username);
  fd.append('dataset', dataset);
  return await fetchJSON(`${API_BASE}/datasets/delete`, { 
    method: 'POST', 
    body: fd 
  });
}

// 文件相关API
async function uploadFiles(username, dataset, files) {
  const fd = new FormData();
  fd.append('username', username);
  fd.append('batchname', dataset);
  
  // 添加所有文件
  if (Array.isArray(files)) {
    files.forEach(file => {
      fd.append('datafiles', file);
    });
  }
  
  return await fetchJSON(`${API_BASE}/upload`, { 
    method: 'POST', 
    body: fd 
  });
}

// 旧模块兼容性预留，默认继续使用 png 模式获取结果
async function processDataset(username, dataset) {
  return await processDatasetData(username, dataset, 'png');
}

async function processDatasetData(username, dataset, renderMode = 'echarts', settings) {
  const fd = new FormData();
  fd.append('username', username);
  fd.append('batchname', dataset);
  fd.append('render_mode', renderMode);
  if (settings !== undefined) fd.append('analysis_config', JSON.stringify(settings));
  return await fetchJSON(`${API_BASE}/process`, { 
    method: 'POST', 
    body: fd 
  });
}

async function getFitConfig(username, dataset) {
  const query = new URLSearchParams({ username, dataset });
  return await fetchJSON(`${API_BASE}/fit-config?${query}`);
}

async function saveFitConfig(username, dataset, settings) {
  return await fetchJSON(`${API_BASE}/fit-config`, {
    method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, dataset, settings })
  });
}

async function checkFileExists(username, dataset, filename) {
  const encodedDataset = encodeDatasetName(dataset);
  const encodedUsername = encodeURIComponent(username);
  const encodedFilename = encodeURIComponent(filename);
  
  try {
    const response = await fetchJSON(
      `${API_BASE}/check-file?username=${encodedUsername}&dataset=${encodedDataset}&filename=${encodedFilename}`
    );
    return response.exists || false;
  } catch (err) {
    console.error('检查文件是否存在失败:', err);
    return false;
  }
}

async function getInputFileCount(username, dataset) {
  try {
    const encodedDataset = encodeDatasetName(dataset);
    const data = await fetchJSON(
      `${API_BASE}/check-inputs?username=${encodeURIComponent(username)}&dataset=${encodedDataset}`
    );
    return data.file_count || 0;
  } catch (err) {
    console.error('获取输入文件数量失败:', err);
    return 0;
  }
}

// 历史数据API
async function getHistory(username) {
  const encodedUsername = encodeURIComponent(username);
  return await fetchJSON(`${API_BASE}/history?username=${encodedUsername}`);
}

// 删除文件API
async function deleteFile(username, dataset, filename) {
  const fd = new FormData();
  fd.append('username', username);
  fd.append('batchname', dataset);
  fd.append('filename', filename);
  return await fetchJSON(`${API_BASE}/delete`, { 
    method: 'POST', 
    body: fd 
  });
}

async function deleteToolResultFile(username, dataset, filename) {
  const fd = new FormData();
  fd.append('username', username);
  fd.append('dataset', dataset);
  fd.append('filename', filename);
  return await fetchJSON(`${API_BASE}/tools/delete-result-file`, {
    method: 'POST',
    body: fd
  });
}

// 检查工具输出图片文件名是否已在当前数据集 results 中存在
async function checkToolOutputFile(username, dataset, outputFilename) {
  return await fetchJSON(`${API_BASE}/tools/check-output-file`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json'
    },
    body: JSON.stringify({
      username,
      dataset,
      output_filename: outputFilename
    })
  });
}

// 获取 Jc 拟合弹窗的 Ic 预填数据
async function getJcFitPrefill(username, dataset) {
  const encodedUsername = encodeURIComponent(username);
  const encodedDataset = encodeDatasetName(dataset);
  return await fetchJSON(
    `${API_BASE}/tools/jc-fit/prefill?username=${encodedUsername}&dataset=${encodedDataset}`
  );
}

// 提交 Jc 拟合参数并生成结果图片
async function createJcFitPlot(params) {
  return await fetchJSON(`${API_BASE}/tools/jc-fit`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json'
    },
    body: JSON.stringify(params)
  });
}

// 提交多 IV 曲线绘图参数并生成结果图片
async function createMultiIvPlot(params) {
  return await fetchJSON(`${API_BASE}/tools/multi-iv-plot`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json'
    },
    body: JSON.stringify(params)
  });
}

// 获取当前数据集可供工具选择的原始输入文件列表
async function getToolInputFiles(username, dataset) {
  const encodedUsername = encodeURIComponent(username);
  const encodedDataset = encodeDatasetName(dataset);
  return await fetchJSON(
    `${API_BASE}/tools/input-files?username=${encodedUsername}&dataset=${encodedDataset}`
  );
}
