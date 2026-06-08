const API_BASE = '/api';

let editingProductId = null;

document.addEventListener('DOMContentLoaded', () => {
  initTabs();
  initModal();
  checkServiceStatus();
  loadProducts();
  loadCalibrationStatus();
  loadTemperatureCalibrationStatus();
  loadTransactions();
  initSimulation();
});

function initTabs() {
  const tabBtns = document.querySelectorAll('.tab-btn');
  const tabContents = document.querySelectorAll('.tab-content');

  tabBtns.forEach(btn => {
    btn.addEventListener('click', () => {
      const tabId = btn.dataset.tab;
      tabBtns.forEach(b => b.classList.remove('active'));
      tabContents.forEach(c => c.classList.remove('active'));
      btn.classList.add('active');
      document.getElementById(`tab-${tabId}`).classList.add('active');
    });
  });
}

function initModal() {
  const modal = document.getElementById('product-modal');
  const closeBtn = modal.querySelector('.modal-close');
  const cancelBtn = modal.querySelector('.modal-cancel');
  const saveBtn = modal.querySelector('.modal-save');
  const addBtn = document.getElementById('add-product-btn');

  addBtn.addEventListener('click', () => openProductModal());
  closeBtn.addEventListener('click', closeModal);
  cancelBtn.addEventListener('click', closeModal);
  saveBtn.addEventListener('click', saveProduct);

  document.getElementById('add-cal-point').addEventListener('click', addCalibrationPoint);
  document.getElementById('perform-calibration').addEventListener('click', performCalibration);

  document.getElementById('add-temp-cal-point').addEventListener('click', addTempCalibrationPoint);
  document.getElementById('perform-temp-calibration').addEventListener('click', performTempCalibration);
  document.getElementById('query-temp-correction').addEventListener('click', queryTempCorrection);

  document.getElementById('simulate-btn').addEventListener('click', runSimulation);
  document.getElementById('refresh-transactions').addEventListener('click', loadTransactions);

  document.getElementById('noise-level').addEventListener('input', (e) => {
    document.getElementById('noise-value').textContent = e.target.value + 'g';
  });

  addCalibrationPoint();
  addCalibrationPoint();
  addCalibrationPoint();
  addCalibrationPoint();

  addTempCalibrationPoint();
  addTempCalibrationPoint();
  addTempCalibrationPoint();
  addTempCalibrationPoint();
}

function openProductModal(product = null) {
  const modal = document.getElementById('product-modal');
  const title = document.getElementById('modal-title');

  if (product) {
    editingProductId = product.id;
    title.textContent = '编辑商品';
    document.getElementById('product-name').value = product.name;
    document.getElementById('product-sku').value = product.sku || '';
    document.getElementById('product-weight').value = product.weight_g;
    document.getElementById('product-price').value = product.price;
    document.getElementById('product-category').value = product.category || '';
    document.getElementById('product-description').value = product.description || '';
  } else {
    editingProductId = null;
    title.textContent = '添加商品';
    document.getElementById('product-name').value = '';
    document.getElementById('product-sku').value = '';
    document.getElementById('product-weight').value = '';
    document.getElementById('product-price').value = '0';
    document.getElementById('product-category').value = '';
    document.getElementById('product-description').value = '';
  }

  modal.classList.remove('hidden');
}

function closeModal() {
  document.getElementById('product-modal').classList.add('hidden');
}

async function checkServiceStatus() {
  try {
    const response = await fetch(`${API_BASE}/health`);
    const data = await response.json();
    const statusEl = document.getElementById('service-status');
    if (data.status === 'ok') {
      statusEl.textContent = '服务正常';
      statusEl.className = 'status-indicator online';
    } else {
      statusEl.textContent = '服务异常';
      statusEl.className = 'status-indicator offline';
    }

    const statusData = await fetch(`${API_BASE}/status`).then(r => r.json());
    document.getElementById('product-count').textContent = `商品: ${statusData.product_count || 0}`;
  } catch (error) {
    document.getElementById('service-status').textContent = '服务离线';
    document.getElementById('service-status').className = 'status-indicator offline';
  }
}

async function loadProducts() {
  try {
    const response = await fetch(`${API_BASE}/products`);
    const data = await response.json();
    renderProducts(data.products || []);
  } catch (error) {
    console.error('加载商品失败:', error);
  }
}

function renderProducts(products) {
  const tbody = document.getElementById('products-table-body');
  if (products.length === 0) {
    tbody.innerHTML = '<tr><td colspan="7" class="loading">暂无商品</td></tr>';
    return;
  }

  tbody.innerHTML = products.map(p => `
    <tr>
      <td>${p.id}</td>
      <td>${p.name}</td>
      <td>${p.sku || '-'}</td>
      <td>${p.weight_g} g</td>
      <td>¥${p.price || '0.00'}</td>
      <td>${p.category || '-'}</td>
      <td>
        <button class="btn btn-secondary btn-sm" onclick="editProduct(${p.id})">编辑</button>
        <button class="btn btn-danger btn-sm" onclick="deleteProduct(${p.id})">删除</button>
      </td>
    </tr>
  `).join('');
}

async function saveProduct() {
  const name = document.getElementById('product-name').value.trim();
  const sku = document.getElementById('product-sku').value.trim();
  const weight = parseFloat(document.getElementById('product-weight').value);
  const price = parseFloat(document.getElementById('product-price').value) || 0;
  const category = document.getElementById('product-category').value.trim();
  const description = document.getElementById('product-description').value.trim();

  if (!name || isNaN(weight)) {
    alert('请填写商品名称和重量');
    return;
  }

  const productData = { name, sku, weight_g: weight, price, category, description };

  try {
    let response;
    if (editingProductId) {
      response = await fetch(`${API_BASE}/products/${editingProductId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(productData),
      });
    } else {
      response = await fetch(`${API_BASE}/products`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(productData),
      });
    }

    if (response.ok) {
      closeModal();
      loadProducts();
      checkServiceStatus();
    } else {
      const data = await response.json();
      alert(data.error || '保存失败');
    }
  } catch (error) {
    alert('保存失败: ' + error.message);
  }
}

async function editProduct(id) {
  try {
    const response = await fetch(`${API_BASE}/products/${id}`);
    const product = await response.json();
    openProductModal(product);
  } catch (error) {
    alert('加载商品失败');
  }
}

async function deleteProduct(id) {
  if (!confirm('确定要删除这个商品吗？')) return;

  try {
    const response = await fetch(`${API_BASE}/products/${id}`, { method: 'DELETE' });
    if (response.ok) {
      loadProducts();
      checkServiceStatus();
    } else {
      alert('删除失败');
    }
  } catch (error) {
    alert('删除失败: ' + error.message);
  }
}

function addCalibrationPoint() {
  const container = document.getElementById('cal-points-container');
  const row = document.createElement('div');
  row.className = 'cal-point-row';
  row.innerHTML = `
    <input type="number" step="0.001" placeholder="电压(V)" class="cal-voltage">
    <input type="number" step="0.1" placeholder="重量(g)" class="cal-weight">
    <button class="btn btn-danger btn-sm remove-cal-point">删除</button>
  `;
  row.querySelector('.remove-cal-point').addEventListener('click', () => {
    if (container.children.length > 1) {
      row.remove();
    }
  });
  container.appendChild(row);
}

async function loadCalibrationStatus() {
  try {
    const response = await fetch(`${API_BASE}/calibration/default`);
    if (response.ok) {
      const data = await response.json();
      document.getElementById('cal-status').textContent = '已校准';
      document.getElementById('cal-degree').textContent = data.degree + '阶';
      document.getElementById('cal-rmse').textContent = data.rmse ? data.rmse.toFixed(3) + ' g' : '-';
      document.getElementById('cal-r2').textContent = data.r_squared ? data.r_squared.toFixed(4) : '-';
    } else {
      document.getElementById('cal-status').textContent = '未校准';
    }
  } catch (error) {
    document.getElementById('cal-status').textContent = '未校准';
  }
}

async function performCalibration() {
  const rows = document.querySelectorAll('.cal-point-row');
  const points = [];

  rows.forEach(row => {
    const v = parseFloat(row.querySelector('.cal-voltage').value);
    const w = parseFloat(row.querySelector('.cal-weight').value);
    if (!isNaN(v) && !isNaN(w)) {
      points.push({ voltage: v, weight: w });
    }
  });

  if (points.length < 4) {
    alert('至少需要4个有效校准点');
    return;
  }

  try {
    const response = await fetch(`${API_BASE}/calibrate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        sensor_id: 'default',
        calibration_points: points,
      }),
    });

    if (response.ok) {
      alert('校准成功！');
      loadCalibrationStatus();
    } else {
      const data = await response.json();
      alert(data.error || '校准失败');
    }
  } catch (error) {
    alert('校准失败: ' + error.message);
  }
}

function initSimulation() {
}

async function runSimulation() {
  const cabinetId = document.getElementById('cabinet-id').value;
  const temperature = parseFloat(document.getElementById('sim-temperature').value);
  const weightDelta = parseFloat(document.getElementById('weight-delta').value);
  const noiseLevel = parseFloat(document.getElementById('noise-level').value);
  const sampleCount = parseInt(document.getElementById('sample-count').value);

  const response = await fetch(`${API_BASE}/products`);
  const data = await response.json();
  const products = data.products || [];

  if (products.length === 0) {
    alert('请先添加商品');
    return;
  }

  const voltageSeries = [];
  const timestamps = [];
  const sampleRate = 100;
  const baseVoltage = 2.5;
  const voltagePerGram = 0.0001;

  for (let i = 0; i < sampleCount; i++) {
    const t = i / sampleCount;
    let baseW = 0;

    if (t < 0.2) {
      baseW = 0;
    } else if (t < 0.35) {
      const progress = (t - 0.2) / 0.15;
      const smooth = progress < 0.5
        ? 2 * progress * progress
        : 1 - Math.pow(-2 * progress + 2, 2) / 2;
      baseW = weightDelta * smooth;
    } else {
      baseW = weightDelta;
    }

    const noise = (Math.random() - 0.5) * noiseLevel * 2;
    const totalW = baseW + noise;
    const voltage = baseVoltage + totalW * voltagePerGram;

    voltageSeries.push(voltage);
    timestamps.push(i / sampleRate);
  }

  try {
    const result = await fetch(`${API_BASE}/weigh-event`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        cabinet_id: cabinetId,
        sensor_id: 'default',
        voltage_series: voltageSeries,
        timestamps: timestamps,
        temperature_c: temperature,
      }),
    });

    const resultData = await result.json();
    renderWeighResult(resultData);
    loadTransactions();
  } catch (error) {
    alert('模拟失败: ' + error.message);
  }
}

function renderWeighResult(data) {
  const panel = document.getElementById('weigh-result');
  panel.classList.remove('hidden');

  document.getElementById('result-action').textContent =
    data.action === 'take' ? '取出商品' : data.action === 'put' ? '放入商品' : '无变化';
  document.getElementById('result-delta').textContent =
    (data.weight_delta > 0 ? '+' : '') + data.weight_delta.toFixed(2) + ' g';
  document.getElementById('result-confidence').textContent =
    ((data.confidence || 0) * 100).toFixed(1) + '%';
  document.getElementById('result-price').textContent = '¥' + (data.total_price || 0).toFixed(2);
  document.getElementById('result-temperature').textContent =
    data.temperature_c !== undefined && data.temperature_c !== null
      ? data.temperature_c.toFixed(1) + ' °C'
      : '未提供';
  document.getElementById('result-temp-correction').textContent =
    data.temperature_correction_applied
      ? data.temperature_correction_factor.toFixed(4)
      : '未启用';

  const itemsBody = document.getElementById('result-items-body');
  const items = data.detected_items || [];
  if (items.length === 0) {
    itemsBody.innerHTML = '<tr><td colspan="4" class="loading">未检测到商品</td></tr>';
  } else {
    itemsBody.innerHTML = items.map(item => `
      <tr>
        <td>${item.product_name}</td>
        <td>${item.quantity}</td>
        <td>${(item.weight_g / item.quantity).toFixed(2)} g</td>
        <td>${item.weight_g.toFixed(2)} g</td>
      </tr>
    `).join('');
  }

  const altContainer = document.getElementById('alternatives-container');
  const alts = data.alternatives || [];
  if (alts.length === 0) {
    altContainer.innerHTML = '<p style="color: #999; font-size: 14px;">无备选方案</p>';
  } else {
    altContainer.innerHTML = alts.map((alt, idx) => {
      const itemsStr = alt.items.map(i => `${i.product_name} x${i.quantity}`).join(', ');
      return `
        <div class="alternative-item">
          方案${idx + 1}: ${itemsStr}
          <span style="float: right; color: #718096;">
            误差: ${alt.error_g.toFixed(2)}g | 置信度: ${(alt.confidence * 100).toFixed(1)}%
          </span>
        </div>
      `;
    }).join('');
  }
}

async function loadTemperatureCalibrationStatus() {
  try {
    const response = await fetch(`${API_BASE}/temperature/calibration/default`);
    if (response.ok) {
      const data = await response.json();
      document.getElementById('temp-cal-status').textContent = '已校准';
      document.getElementById('temp-cal-ref-temp').textContent = data.reference_temp + ' °C';
      document.getElementById('temp-cal-degree').textContent = data.degree + '阶';
      document.getElementById('temp-cal-rmse').textContent = data.rmse ? data.rmse.toFixed(4) : '-';
    } else {
      document.getElementById('temp-cal-status').textContent = '未校准';
    }
  } catch (error) {
    document.getElementById('temp-cal-status').textContent = '未校准';
  }
}

function addTempCalibrationPoint() {
  const container = document.getElementById('temp-cal-points-container');
  const row = document.createElement('div');
  row.className = 'cal-point-row';
  row.innerHTML = `
    <input type="number" step="0.1" placeholder="温度(°C)" class="temp-cal-temperature">
    <input type="number" step="0.1" placeholder="测量重量(g)" class="temp-cal-weight">
    <button class="btn btn-danger btn-sm remove-temp-cal-point">删除</button>
  `;
  row.querySelector('.remove-temp-cal-point').addEventListener('click', () => {
    if (container.children.length > 1) {
      row.remove();
    }
  });
  container.appendChild(row);
}

async function performTempCalibration() {
  const referenceWeight = parseFloat(document.getElementById('temp-ref-weight').value);
  const rows = document.querySelectorAll('.temp-cal-point-row');
  const measurements = [];

  rows.forEach(row => {
    const t = parseFloat(row.querySelector('.temp-cal-temperature').value);
    const w = parseFloat(row.querySelector('.temp-cal-weight').value);
    if (!isNaN(t) && !isNaN(w)) {
      measurements.push({ temperature_c: t, measured_weight_g: w });
    }
  });

  if (referenceWeight <= 0) {
    alert('请输入有效的参考重量');
    return;
  }

  if (measurements.length < 4) {
    alert('至少需要4个有效温度校准点');
    return;
  }

  try {
    const response = await fetch(`${API_BASE}/temperature/calibrate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        sensor_id: 'default',
        reference_weight: referenceWeight,
        measurements: measurements,
        degree: 2,
        reference_temp: 25.0,
      }),
    });

    if (response.ok) {
      const data = await response.json();
      alert(`温度校准成功！\nRMSE: ${data.rmse.toFixed(4)}\n系数: ${data.coefficients.map(c => c.toFixed(6)).join(', ')}`);
      loadTemperatureCalibrationStatus();
    } else {
      const data = await response.json();
      alert(data.error || '温度校准失败');
    }
  } catch (error) {
    alert('温度校准失败: ' + error.message);
  }
}

async function queryTempCorrection() {
  const temperature = parseFloat(document.getElementById('temp-query').value);

  try {
    const response = await fetch(`${API_BASE}/temperature/correction?sensor_id=default&temperature_c=${temperature}`);
    const data = await response.json();

    const resultDiv = document.getElementById('temp-correction-result');
    resultDiv.classList.remove('hidden');

    document.getElementById('query-correction-factor').textContent = data.correction_factor.toFixed(6);
    document.getElementById('query-in-range').textContent =
      data.calibration_active ? (data.in_calibration_range ? '是 ✓' : '否 ⚠') : '未校准';
    document.getElementById('query-temp-range').textContent =
      data.calibration_active
        ? `${data.calibration_min_temp.toFixed(1)} ~ ${data.calibration_max_temp.toFixed(1)} °C`
        : '-';
  } catch (error) {
    alert('查询失败: ' + error.message);
  }
}

async function loadTransactions() {
  try {
    const response = await fetch(`${API_BASE}/transactions?limit=20`);
    const data = await response.json();
    renderTransactions(data.transactions || []);
  } catch (error) {
    console.error('加载交易记录失败:', error);
  }
}

function renderTransactions(transactions) {
  const tbody = document.getElementById('transactions-table-body');
  if (transactions.length === 0) {
    tbody.innerHTML = '<tr><td colspan="7" class="loading">暂无记录</td></tr>';
    return;
  }

  tbody.innerHTML = transactions.map(t => `
    <tr>
      <td>${t.id}</td>
      <td>${t.cabinet_id}</td>
      <td>${(t.weight_delta || 0).toFixed(2)} g</td>
      <td class="action-${t.weight_delta < 0 ? 'take' : 'put'}">${t.weight_delta < 0 ? '取出' : '放入'}</td>
      <td>${((t.confidence || 0) * 100).toFixed(1)}%</td>
      <td class="status-${t.status}">${t.status === 'completed' ? '完成' : t.status}</td>
      <td>${t.created_at ? new Date(t.created_at).toLocaleString() : '-'}</td>
    </tr>
  `).join('');
}
