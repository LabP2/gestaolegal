/** Telas acessíveis sem estar autenticado. */
// `/plataforma` tem sessão própria (cookie `plataforma_token`), conferida no
// layout dela; para o sistema do NPJ, ela é pública.
const ROTAS_PUBLICAS = ['/login', '/esqueci-a-senha', '/redefinir-senha', '/plataforma'];

/** Se a rota dispensa sessão (o prefixo cobre /redefinir-senha/<token>). */
export function ehRotaPublica(pathname: string): boolean {
	return ROTAS_PUBLICAS.some((rota) => pathname === rota || pathname.startsWith(`${rota}/`));
}

/**
 * Destino seguro para voltar depois do login: só caminho deste site. "//host",
 * "/\\host" e afins viram "/" (o parser de URL os trata como outro site).
 */
export function destinoInterno(valor: string | null | undefined): string {
	const base = 'http://interno.invalid';
	if (!valor?.startsWith('/')) return '/';
	try {
		const url = new URL(valor, base);
		if (url.origin !== base || url.pathname === '/login') return '/';
		return url.pathname + url.search + url.hash;
	} catch {
		return '/';
	}
}

/** `/login` com `redirectTo` para a tela atual (ou só `/login` nas telas públicas). */
export function loginVoltandoPara(url: { pathname: string; search: string }): string {
	if (ehRotaPublica(url.pathname)) return '/login';
	return `/login?redirectTo=${encodeURIComponent(url.pathname + url.search)}`;
}
