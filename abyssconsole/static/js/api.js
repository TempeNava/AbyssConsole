// Talking to the panel's JSON API.
async function call(method, path, body) {
  const options = { method, headers: {}, credentials: 'same-origin' };
  if (method === 'POST') {
    options.headers['X-Panel'] = '1';
    options.headers['Content-Type'] = 'application/json';
    options.body = JSON.stringify(body || {});
  }
  const response = await fetch(path, options);
  const data = await response.json().catch(() => ({}));
  if (response.status === 401 && path !== '/api/login') window.dispatchEvent(new Event('logged-out'));
  if (!response.ok) throw Object.assign(new Error(data.error || `Request failed (${response.status})`), { data, status: response.status });
  return data;
}

export const get = (path) => call('GET', path);
export const post = (path, body) => call('POST', path, body);

// Upload with progress. `onProgress` gets 0..1.
export function upload(file, kind, onProgress, path = '') {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open('POST', `/api/upload?kind=${kind}&name=${encodeURIComponent(file.name)}&path=${encodeURIComponent(path)}`);
    request.setRequestHeader('X-Panel', '1');
    request.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
    request.onload = () => {
      const data = JSON.parse(request.responseText || '{}');
      request.status < 300 ? resolve(data) : reject(new Error(data.error || 'Upload failed'));
    };
    request.onerror = () => reject(new Error('Upload failed. Is the panel still running?'));
    request.send(file);
  });
}
