<script lang="ts">
	/**
	 * Rodapé institucional: crédito ao LabP² e logos (brancos, sobre fundo
	 * escuro) do LabP², da Faculdade de Direito e da UFMG.
	 *
	 * Fica grudado na base da janela (sticky) e continua visível enquanto a
	 * página rola; o fundo é opaco para o conteúdo passar por trás sem borrar.
	 * Sempre numa linha: no celular só "LabP²" e logos pequenos; o texto por
	 * extenso aparece a partir de sm/lg (oculto via display, o alt dá o crédito).
	 */
	let { class: className = '' }: { class?: string } = $props();
</script>

<footer class="sticky bottom-0 z-10 bg-slate-900 text-slate-300 {className}">
	<div
		class="flex w-full min-w-0 items-center justify-between gap-4 px-4 py-1 sm:py-1.5 lg:px-6 lg:py-2"
	>
		<p class="min-w-0 truncate text-xs">
			<span class="hidden sm:inline">Desenvolvido por</span>
			<a
				href="https://labp2.direito.ufmg.br/"
				target="_blank"
				rel="noopener noreferrer"
				class="font-semibold text-white underline-offset-2 hover:underline"
			>
				LabP²
			</a>
			<span class="hidden lg:inline">
				· Laboratório de Tecnologias Públicas para o Setor Público · Faculdade de Direito da UFMG
			</span>
		</p>
		<div
			class="flex shrink-0 items-center gap-3 opacity-70 transition-opacity hover:opacity-100 sm:gap-4 lg:gap-5"
		>
			<a
				href="https://labp2.direito.ufmg.br/"
				target="_blank"
				rel="noopener noreferrer"
				title="LabP²"
			>
				<img src="/logos/labp2-branco.png" alt="LabP²" class="h-5 w-auto sm:h-7 lg:h-8" />
			</a>
			<a
				href="https://www.direito.ufmg.br/"
				target="_blank"
				rel="noopener noreferrer"
				title="Faculdade de Direito da UFMG"
			>
				<img
					src="/logos/fdufmg-branco.png"
					alt="Faculdade de Direito da UFMG"
					class="h-4 w-auto sm:h-6 lg:h-7"
				/>
			</a>
			<a href="https://ufmg.br/" target="_blank" rel="noopener noreferrer" title="UFMG">
				<img src="/logos/ufmg-branco.png" alt="UFMG" class="h-3.5 w-auto sm:h-5" />
			</a>
		</div>
	</div>
</footer>
