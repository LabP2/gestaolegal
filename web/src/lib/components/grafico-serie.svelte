<script lang="ts">
	import { BarChart } from 'echarts/charts';
	import { GridComponent, TooltipComponent } from 'echarts/components';
	import { init, use, type EChartsType } from 'echarts/core';
	import { SVGRenderer } from 'echarts/renderers';
	import { onMount } from 'svelte';

	use([BarChart, GridComponent, TooltipComponent, SVGRenderer]);

	let {
		rotulo,
		periodos,
		valores,
		ocultos = [],
		parcial = false
	}: {
		rotulo: string;
		periodos: string[];
		/** Nulo = contagem oculta: sem barra, rótulo de `ocultos` (ou "< 5"). */
		valores: (number | null)[];
		ocultos?: (string | null)[];
		/** A última coluna ainda está em curso (o período termina hoje). */
		parcial?: boolean;
	} = $props();

	// Mesmos pares validados de grafico-barras.svelte.
	const PALETA = {
		claro: { serie: '#257de0', texto: '#191919', apoio: '#666666' },
		escuro: { serie: '#338ced', texto: '#efefef', apoio: '#9c9c9c' }
	};

	let elemento: HTMLDivElement;
	let grafico = $state.raw<EChartsType>();

	onMount(() => {
		const instancia = init(elemento, undefined, { renderer: 'svg' });
		const observador = new ResizeObserver(() => instancia.resize());
		observador.observe(elemento);
		grafico = instancia;
		return () => {
			observador.disconnect();
			instancia.dispose();
		};
	});

	$effect(() => {
		if (!grafico) return;
		const cor = document.documentElement.classList.contains('dark') ? PALETA.escuro : PALETA.claro;
		const ultima = periodos.length - 1;
		grafico.setOption(
			{
				animation: false,
				textStyle: { fontFamily: 'Montserrat, sans-serif', color: cor.texto },
				tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, confine: true },
				grid: { left: 40, right: 16, top: 24, bottom: 28 },
				xAxis: {
					type: 'category',
					data: periodos.map((p, i) => (parcial && i === ultima ? `${p}*` : p)),
					axisTick: { show: false },
					axisLine: { lineStyle: { color: cor.apoio } },
					axisLabel: { color: cor.texto }
				},
				yAxis: {
					type: 'value',
					minInterval: 1,
					axisLabel: { color: cor.apoio },
					splitLine: { lineStyle: { color: cor.apoio, opacity: 0.2 } }
				},
				series: [
					{
						name: rotulo,
						type: 'bar',
						barMaxWidth: 32,
						data: valores.map((value, i) => ({
							value: value ?? 0,
							itemStyle: {
								color: cor.serie,
								borderRadius: [4, 4, 0, 0],
								// Coluna parcial mais clara: o mês ainda não terminou.
								opacity: parcial && i === ultima ? 0.45 : 1
							}
						})),
						label: {
							show: periodos.length <= 24,
							position: 'top',
							color: cor.texto,
							formatter: (p: { dataIndex: number }) =>
								valores[p.dataIndex] === null
									? (ocultos[p.dataIndex] ?? '< 5')
									: String(valores[p.dataIndex])
						}
					}
				]
			},
			{ notMerge: true }
		);
	});
</script>

<div bind:this={elemento} role="img" aria-label={rotulo} class="h-64 w-full"></div>
