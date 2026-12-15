import { dev } from '$app/env';
import { PUBLIC_API_URL } from '$app/env/public';
import { ApiException, type ApiResponse } from './types/api-response';
import { unidadeAtivaId } from './stores/unidade';
import { loginVoltandoPara } from './utils/rotas';

function getAuthToken(): string | null {
	if (typeof document === 'undefined') return null;

	const cookie = document.cookie.split('; ').find((row) => row.startsWith('auth_token='));

	return cookie ? cookie.split('=')[1] : null;
}

const isNonEmpty = (value: string | undefined | null) =>
	value !== undefined && value !== null && value.trim().length > 0;

const resolveConfiguredApiUrl = () => {
	const configured = PUBLIC_API_URL;
	return isNonEmpty(configured) ? configured!.trim() : null;
};

export const getApiBaseUrl = () => {
	const configuredUrl = resolveConfiguredApiUrl();

	if (dev) {
		console.log('Using configured API URL:', configuredUrl);
		return `${configuredUrl}/api`;
	}

	console.log('Using same origin API URL and delegating nginx to proxy requests');
	return '/api';
};

function urlDaApi(endpoint: string): string {
	const cleanEndpoint = endpoint.startsWith('/') ? endpoint.slice(1) : endpoint;
	return `${getApiBaseUrl()}/${cleanEndpoint}`;
}

/** Token e unidade ativa: o que toda chamada à API leva. */
function cabecalhosDaApi(headers: Headers): Headers {
	const token = getAuthToken();

	if (token) {
		headers.set('Authorization', `Bearer ${token}`);
	}

	// A API exige a unidade ativa em quase toda rota; as poucas que não exigem
	// (auth/*, user/me, user/opcoes, unidades do seletor) ignoram o header.
	// Quem passa o header fixa a unidade (ex.: a da busca), mesmo após trocar a ativa.
	const unidadeId = unidadeAtivaId();

	if (unidadeId !== null && !headers.has('X-Unidade-Id')) {
		headers.set('X-Unidade-Id', String(unidadeId));
	}
	return headers;
}

function sessaoExpirada() {
	if (typeof document !== 'undefined') {
		document.cookie = 'auth_token=; Path=/; Expires=Thu, 01 Jan 1970 00:00:01 GMT;';
	}

	// Volta para esta tela depois do login; o rascunho local (#326) fica guardado.
	if (typeof window !== 'undefined' && window.location.pathname !== '/login') {
		window.location.href = loginVoltandoPara(window.location);
	}
}

export async function apiFetch(
	endpoint: string,
	options: RequestInit = {},
	customFetch: typeof fetch = fetch
): Promise<Response> {
	const headers = cabecalhosDaApi(new Headers(options.headers || {}));

	if (options.body && typeof options.body === 'string' && !headers.has('Content-Type')) {
		headers.set('Content-Type', 'application/json');
	}

	const response = await customFetch(urlDaApi(endpoint), {
		...options,
		headers,
		credentials: 'include'
	});

	if (response.status === 401) {
		sessaoExpirada();
	}

	return response;
}

/**
 * POST de formulário com progresso do envio, que o `fetch` não informa.
 * Mesmos cabeçalhos e mesmo tratamento de sessão expirada do `apiFetch`.
 * Cancelar pelo `signal` rejeita com `AbortError`.
 */
export function enviarComProgresso<T>(
	endpoint: string,
	body: FormData,
	onProgress: (fracao: number) => void,
	signal?: AbortSignal
): Promise<T> {
	return new Promise<T>((resolve, reject) => {
		const abortado = () => reject(new DOMException('Envio cancelado', 'AbortError'));
		if (signal?.aborted) return abortado();

		const xhr = new XMLHttpRequest();
		xhr.open('POST', urlDaApi(endpoint));
		xhr.withCredentials = true;
		cabecalhosDaApi(new Headers()).forEach((valor, nome) => xhr.setRequestHeader(nome, valor));
		xhr.upload.onprogress = (e) => {
			if (e.lengthComputable) onProgress(e.loaded / e.total);
		};
		xhr.onload = () => {
			if (xhr.status === 401) sessaoExpirada();
			unwrapApiResponse<T>(
				new Response(xhr.responseText, { status: xhr.status, statusText: xhr.statusText })
			).then(resolve, reject);
		};
		xhr.onerror = () => reject(new ApiException('Falha de conexão ao enviar o arquivo'));
		xhr.onabort = abortado;
		signal?.addEventListener('abort', () => xhr.abort(), { once: true });
		xhr.send(body);
	});
}

export async function unwrapApiResponse<T>(response: Response): Promise<T> {
	let apiResponse: ApiResponse<T>;
	try {
		apiResponse = await response.json();
	} catch {
		throw new ApiException(
			response.status === 403
				? 'Você não tem permissão para executar esta ação. Contate o administrador.'
				: response.status === 413
					? 'O arquivo excede o tamanho máximo de 100 MB'
					: 'Erro na requisição',
			undefined,
			undefined,
			response.status
		);
	}

	if (!apiResponse.success) {
		throw new ApiException(
			apiResponse.error?.message || 'Erro na requisição',
			apiResponse.error?.code,
			apiResponse.error?.details,
			response.status
		);
	}

	return apiResponse.data as T;
}

async function apiData<T>(
	endpoint: string,
	options?: RequestInit,
	customFetch?: typeof fetch
): Promise<T> {
	const response = await apiFetch(endpoint, options, customFetch);
	return unwrapApiResponse<T>(response);
}

export const api = {
	get: <T>(endpoint: string, options?: RequestInit, customFetch?: typeof fetch) =>
		apiData<T>(endpoint, { ...options, method: 'GET' }, customFetch),

	post: <T>(endpoint: string, data?: any, options?: RequestInit, customFetch?: typeof fetch) =>
		apiData<T>(
			endpoint,
			{
				...options,
				method: 'POST',
				body: data instanceof FormData ? data : data ? JSON.stringify(data) : undefined
			},
			customFetch
		),

	put: <T>(endpoint: string, data?: any, options?: RequestInit, customFetch?: typeof fetch) =>
		apiData<T>(
			endpoint,
			{
				...options,
				method: 'PUT',
				body: data instanceof FormData ? data : data ? JSON.stringify(data) : undefined
			},
			customFetch
		),

	patch: <T>(endpoint: string, data?: any, options?: RequestInit, customFetch?: typeof fetch) =>
		apiData<T>(
			endpoint,
			{
				...options,
				method: 'PATCH',
				body: data instanceof FormData ? data : data ? JSON.stringify(data) : undefined
			},
			customFetch
		),

	delete: <T = void>(endpoint: string, options?: RequestInit, customFetch?: typeof fetch) =>
		apiData<T>(endpoint, { ...options, method: 'DELETE' }, customFetch)
};
