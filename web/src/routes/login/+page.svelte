<script lang="ts">
	import { goto } from '$app/navigation';
	import AppFooter from '#lib/components/app-footer.svelte';
	import AvisoDemo from '#lib/components/aviso-demo.svelte';
	import { Button } from '#lib/components/ui/button/index.ts';
	import { Input } from '#lib/components/ui/input/index.ts';
	import * as Form from '#lib/components/ui/form/index.ts';
	import Eye from '@lucide/svelte/icons/eye';
	import EyeOff from '@lucide/svelte/icons/eye-off';
	import SimpleInput from '#lib/components/forms/simple-input.svelte';
	import { loginSchema, type LoginData } from '#lib/forms/schemas/login-schema.ts';
	import { toast } from 'svelte-sonner';
	import { api } from '#lib/api-client.ts';
	import { ApiException, type User } from '#lib/types/index.ts';
	import { sincronizarUnidades } from '#lib/stores/unidade.ts';
	import LoaderCircle from '@lucide/svelte/icons/loader-circle';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import { superForm } from 'sveltekit-superforms';
	import { zod4Client } from 'sveltekit-superforms/adapters';
	import type { PageData } from './$types';
	import { page } from '$app/state';
	import { destinoInterno } from '#lib/utils/rotas.ts';

	let { data }: { data: PageData } = $props();

	/** Aviso exibido junto ao formulário quando o login não é aceito. */
	let mostrarSenha = $state(false);
	let erroLogin = $state<string | null>(null);

	const form = superForm<LoginData>(data.form, {
		SPA: true,
		validators: zod4Client(loginSchema),
		resetForm: false,
		onSubmit: async ({ formData }) => {
			const payload = Object.fromEntries(formData) as LoginData;
			payload.email = payload.email.trim();
			erroLogin = null;

			try {
				const responseData = await api.post<{ token: string; user: User }>('auth/login', payload);

				if (responseData?.token && typeof document !== 'undefined') {
					const maxAge = 60 * 60 * 8; // 8 hours
					const secureFlag =
						typeof window !== 'undefined' && window.location.protocol === 'https:'
							? '; Secure'
							: '';
					document.cookie = `auth_token=${responseData.token}; Path=/; Max-Age=${maxAge}; SameSite=Strict${secureFlag}`;
				}

				// Sem unidade ativa toda chamada seguinte volta 400; o login é o
				// primeiro ponto em que a lista de unidades do usuário aparece.
				sincronizarUnidades(responseData?.user?.unidades);

				toast.success('Login realizado com sucesso!');

				const redirectTo = destinoInterno(page.url.searchParams.get('redirectTo'));
				// replace: o login não vira "tela anterior" para o Voltar.
				goto(redirectTo, { replace: true });
			} catch (err) {
				if (err instanceof ApiException) {
					// 401 = e-mail não cadastrado ou senha incorreta. A API não
					// diferencia os dois casos de propósito, para não permitir
					// descobrir quais e-mails existem.
					erroLogin =
						err.statusCode === 401
							? 'E-mail ou senha incorretos. Verifique os dados e tente novamente.'
							: err.message;
				} else {
					console.error('Login error:', err);
					erroLogin = 'Não foi possível conectar ao servidor. Tente novamente em instantes.';
				}
				toast.error(erroLogin);
			}
		}
	});

	const { form: formData, enhance, delayed } = form;
</script>

<div
	class="flex min-h-screen flex-col bg-gradient-to-br from-primary via-accent via-70% to-secondary"
>
	<div class="flex flex-1 items-center justify-center px-4 py-12 sm:px-6 lg:px-8">
		<div class="w-full max-w-md space-y-6">
			<img
				src="/logo-gestao-legal.png"
				alt="Gestão Legal"
				class="mx-auto w-96 max-w-full drop-shadow-lg"
			/>

			<AvisoDemo variante="cartao" />

			<div class="space-y-8 rounded-xl bg-white/80 p-8 shadow-lg backdrop-blur-md">
				<!-- O nome do sistema já aparece no logo acima; aqui basta a ação. -->
				<h2 class="text-center text-xl font-extrabold text-gray-900">Acesse sua conta</h2>

				{#if erroLogin}
					<div
						role="alert"
						aria-live="assertive"
						class="flex items-start gap-2 rounded-md border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive"
					>
						<TriangleAlert class="mt-0.5 h-4 w-4 shrink-0" />
						<div class="space-y-1">
							<p>{erroLogin}</p>
							<p class="mt-4 text-center text-sm text-gray-600">
								<a href="/esqueci-a-senha" class="font-medium text-primary hover:underline">
									Esqueci minha senha
								</a>
							</p>
						</div>
					</div>
				{/if}

				<form method="POST" use:enhance class="space-y-8">
					<SimpleInput
						{form}
						name="email"
						label="Email"
						bind:value={$formData.email}
						autocomplete="email"
					/>
					<Form.Field {form} name="password">
						<Form.Control>
							{#snippet children({ props })}
								<Form.Label>Senha</Form.Label>
								<div class="relative">
									<Input
										{...props}
										type={mostrarSenha ? 'text' : 'password'}
										bind:value={$formData.password}
										autocomplete="current-password"
										class="pr-12"
									/>
									<button
										type="button"
										class="absolute inset-y-0 right-0 flex w-11 items-center justify-center rounded-r-md text-muted-foreground hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
										aria-label={mostrarSenha ? 'Ocultar senha' : 'Mostrar senha'}
										aria-controls={props.id}
										aria-pressed={mostrarSenha}
										onclick={() => (mostrarSenha = !mostrarSenha)}
									>
										{#if mostrarSenha}<EyeOff class="h-4 w-4" aria-hidden="true" />{:else}<Eye
												class="h-4 w-4"
												aria-hidden="true"
											/>{/if}
									</button>
								</div>
							{/snippet}
						</Form.Control>
						<Form.FieldErrors />
					</Form.Field>
					<Button type="submit" class="h-12 w-full">
						{#if $delayed}
							<div class="flex items-center gap-2">
								<span>Carregando...</span>
								<LoaderCircle class="h-4 w-4 animate-spin" />
							</div>
						{:else}
							Entrar
						{/if}
					</Button>
				</form>

				<p class="mt-4 text-center text-sm text-gray-600">
					<a href="/esqueci-a-senha" class="font-medium text-primary hover:underline">
						Esqueci minha senha
					</a>
				</p>
			</div>
		</div>
	</div>
	<AppFooter />
</div>
