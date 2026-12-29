@php
    $page = route('plugin.page', ['plugin' => 'MtrRoute']);
    // [classe do selo, texto] de uma coleta
    $state = function (?array $d): array {
        if (! $d) return ['label-default', 'sem coleta'];
        if (($d['status'] ?? 0) != 1) return ['label-default', 'falhou'];
        $loss = (float) $d['dst']['loss'];
        $class = $loss > 5 ? 'label-danger' : ($loss > 0 ? 'label-warning' : 'label-success');
        return [$class, number_format($loss, 1, ',', '') . '% de perda'];
    };
    $when = fn (?array $d) => $d ? \Carbon\Carbon::createFromTimestamp($d['time'], config('app.timezone'))->format('d/m H:i') : '-';
    $ms = fn ($v) => number_format((float) $v, 1, ',', '');
@endphp

<div class="container-fluid">
@if($selected)
    <p><a href="{{ $page }}">&larr; Todos os destinos</a></p>
    <h3>{{ $selected['name'] }} <small>{{ $selected['host'] }}</small></h3>

    @if(! $shown)
        <div class="alert alert-info">Ainda não há coleta para este destino.</div>
    @elseif(($shown['status'] ?? 0) != 1)
        <div class="alert alert-warning">{{ $when($shown) }}: a coleta falhou: {{ $shown['error'] ?? '' }}</div>
    @else
        @php
            [$class, $text] = $state($shown);
            $start = (int) ($shown['start']['hop'] ?? 0);
        @endphp
        <p>
            <strong>{{ $when($shown) }}</strong>
            <span class="label {{ $class }}">{{ $text }}</span>
            latência {{ $ms($shown['dst']['latency']) }} ms
            @if($start) · perda começou no salto {{ $start }} ({{ $shown['start']['ip'] }}) @endif
        </p>
        <div class="table-responsive">
        <table class="table table-condensed table-hover">
            <thead><tr>
                <th class="text-right">Salto</th><th>ASN</th><th>IP</th><th>DNS</th>
                <th class="text-right">Perda %</th><th class="text-right">Env.</th><th class="text-right">Último ms</th>
                <th class="text-right">Média ms</th><th class="text-right">Melhor ms</th><th class="text-right">Pior ms</th>
                <th class="text-right">Desv. ms</th>
            </tr></thead>
            <tbody>
            @foreach($shown['hops'] as $hop)
                <tr class="{{ $start == $hop['hop'] ? 'danger' : ($hop['loss'] > 0 ? ($start && $hop['hop'] > $start ? '' : 'warning') : '') }}">
                    <td class="text-right">{{ $start == $hop['hop'] ? '> ' : '' }}{{ $hop['hop'] }}</td>
                    <td>{{ ($hop['asn'] ?? '') ?: '-' }}</td>
                    <td>{{ $hop['ip'] }}</td>
                    <td>{{ ($hop['name'] ?? '') ?: '-' }}</td>
                    <td class="text-right">@if($hop['loss'] > 0)<strong>{{ $ms($hop['loss']) }}</strong>@else{{ $ms($hop['loss']) }}@endif</td>
                    <td class="text-right">{{ $hop['sent'] ?? '-' }}</td>
                    <td class="text-right">{{ $ms($hop['last'] ?? 0) }}</td>
                    <td class="text-right">{{ $ms($hop['latency']) }}</td>
                    <td class="text-right">{{ $ms($hop['best'] ?? 0) }}</td>
                    <td class="text-right">{{ $ms($hop['worst'] ?? 0) }}</td>
                    <td class="text-right">{{ $ms($hop['stdev'] ?? 0) }}</td>
                </tr>
            @endforeach
            </tbody>
        </table>
        </div>
    @endif

    <h4>Coletas anteriores</h4>
    <p>
    @forelse($history as $stamp => $item)
        <a href="{{ $page }}?{{ http_build_query(['host' => $selected['host'], 't' => $stamp]) }}"
           class="label {{ $state($item)[0] }}" title="{{ $state($item)[1] }}"
           style="display:inline-block; margin:0 3px 6px 0; font-size:12px;">{{ $when($item) }}</a>
    @empty
        O histórico começa na próxima coleta.
    @endforelse
    </p>
@else
    <h3>MTR Route <small>últimas coletas</small></h3>
    <div class="table-responsive">
    <table class="table table-striped table-hover">
        <thead><tr><th>Destino</th><th>Endereço</th><th>Última coleta</th><th>Resultado</th>
            <th class="text-right">Latência ms</th><th class="text-right">Saltos</th><th>Início da perda</th>
            <th>Últimas 12</th></tr></thead>
        <tbody>
        @forelse($targets as $target)
            @php
                $last = $target['last'];
                $ok = $last && ($last['status'] ?? 0) == 1;
                $url = $page . '?' . http_build_query(['host' => $target['host']]);
            @endphp
            <tr>
                <td><a href="{{ $url }}"><strong>{{ $target['name'] }}</strong></a></td>
                <td>{{ $target['host'] }}</td>
                <td>{{ $when($last) }}</td>
                <td><span class="label {{ $state($last)[0] }}">{{ $state($last)[1] }}</span></td>
                <td class="text-right">{{ $ok ? $ms($last['dst']['latency']) : '-' }}</td>
                <td class="text-right">{{ $ok ? count($last['hops']) : '-' }}</td>
                <td>{{ $ok && $last['start']['hop'] ? 'salto ' . $last['start']['hop'] . ' (' . $last['start']['ip'] . ')' : '-' }}</td>
                <td style="white-space:nowrap">
                    @foreach($target['recent'] as $stamp => $item)
                        <a href="{{ $url }}&amp;{{ http_build_query(['t' => $stamp]) }}" class="label {{ $state($item)[0] }}"
                           title="{{ $when($item) }}: {{ $state($item)[1] }}">&nbsp;</a>
                    @endforeach
                </td>
            </tr>
        @empty
            <tr><td colspan="8">Nenhum serviço do tipo mtr_route cadastrado.</td></tr>
        @endforelse
        </tbody>
    </table>
    </div>
@endif
</div>
