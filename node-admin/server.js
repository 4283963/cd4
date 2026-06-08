const express = require('express');
const cors = require('cors');
const axios = require('axios');
const path = require('path');

const app = express();
const PORT = process.env.PORT || 3000;
const PYTHON_API_URL = process.env.PYTHON_API_URL || 'http://localhost:5001';

app.use(cors());
app.use(express.json({ limit: '10mb' }));
app.use(express.static(path.join(__dirname, 'public')));

async function proxyRequest(method, path, data, params) {
  try {
    const url = `${PYTHON_API_URL}${path}`;
    const response = await axios({
      method,
      url,
      data,
      params,
      timeout: 30000,
    });
    return response.data;
  } catch (error) {
    if (error.response) {
      return error.response.data;
    }
    throw error;
  }
}

app.get('/api/health', async (req, res) => {
  try {
    const data = await proxyRequest('GET', '/api/health');
    res.json(data);
  } catch (error) {
    res.status(503).json({ status: 'error', message: 'Python服务不可达' });
  }
});

app.get('/api/status', async (req, res) => {
  try {
    const data = await proxyRequest('GET', '/api/status');
    res.json(data);
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

app.get('/api/products', async (req, res) => {
  try {
    const data = await proxyRequest('GET', '/api/products');
    res.json(data);
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

app.post('/api/products', async (req, res) => {
  try {
    const data = await proxyRequest('POST', '/api/products', req.body);
    res.status(201).json(data);
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

app.get('/api/products/:id', async (req, res) => {
  try {
    const data = await proxyRequest('GET', `/api/products/${req.params.id}`);
    res.json(data);
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

app.put('/api/products/:id', async (req, res) => {
  try {
    const data = await proxyRequest('PUT', `/api/products/${req.params.id}`, req.body);
    res.json(data);
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

app.delete('/api/products/:id', async (req, res) => {
  try {
    const data = await proxyRequest('DELETE', `/api/products/${req.params.id}`);
    res.json(data);
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

app.post('/api/calibrate', async (req, res) => {
  try {
    const data = await proxyRequest('POST', '/api/calibrate', req.body);
    res.json(data);
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

app.get('/api/calibration/:sensorId', async (req, res) => {
  try {
    const data = await proxyRequest('GET', `/api/calibration/${req.params.sensorId}`);
    res.json(data);
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

app.post('/api/weigh-event', async (req, res) => {
  try {
    const data = await proxyRequest('POST', '/api/weigh-event', req.body);
    res.json(data);
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

app.post('/api/solve-combination', async (req, res) => {
  try {
    const data = await proxyRequest('POST', '/api/solve-combination', req.body);
    res.json(data);
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

app.get('/api/transactions', async (req, res) => {
  try {
    const data = await proxyRequest('GET', '/api/transactions', null, req.query);
    res.json(data);
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

app.get('/api/transactions/:id', async (req, res) => {
  try {
    const data = await proxyRequest('GET', `/api/transactions/${req.params.id}`);
    res.json(data);
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

app.post('/api/temperature/calibrate', async (req, res) => {
  try {
    const data = await proxyRequest('POST', '/api/temperature/calibrate', req.body);
    res.json(data);
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

app.get('/api/temperature/calibration/:sensorId', async (req, res) => {
  try {
    const data = await proxyRequest('GET', `/api/temperature/calibration/${req.params.sensorId}`);
    res.json(data);
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

app.get('/api/temperature/correction', async (req, res) => {
  try {
    const data = await proxyRequest('GET', '/api/temperature/correction', null, req.query);
    res.json(data);
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

app.get('*', (req, res) => {
  res.sendFile(path.join(__dirname, 'public', 'index.html'));
});

app.listen(PORT, () => {
  console.log(`管理后台运行在 http://localhost:${PORT}`);
  console.log(`Python API地址: ${PYTHON_API_URL}`);
});
