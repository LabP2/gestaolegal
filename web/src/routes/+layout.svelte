<script lang="ts">
	import '../app.css';
	import { browser } from '$app/env';
	import { afterNavigate, goto } from '$app/navigation';
	import { aoNavegar } from '#lib/navegacao.ts';
	import { onMount } from 'svelte';
	import { page } from '$app/state';
	import { Toaster } from 'svelte-sonner';
	import { ehRotaPublica, loginVoltandoPara } from '#lib/utils/rotas.ts';

	let { children } = $props();

	afterNavigate(aoNavegar);

	onMount(() => {
		if (browser) {
			const hasAuthToken = document.cookie.split('; ').find((row) => row.startsWith('auth_token='));
			if (!hasAuthToken && !ehRotaPublica(page.url.pathname)) {
				goto(loginVoltandoPara(page.url));
			}
		}
	});
</script>

<!-- No layout raiz para que as telas públicas (login, recuperação de senha) também
	 exibam toasts: antes ele ficava só no layout do dashboard e os erros
	 dessas telas eram emitidos sem nada que os renderizasse. -->
<Toaster position="top-center" richColors />

{@render children?.()}
