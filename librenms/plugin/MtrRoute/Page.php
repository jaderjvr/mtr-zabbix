<?php

namespace App\Plugins\MtrRoute;

use App\Models\Service;
use App\Plugins\Hooks\PageHook;
use Illuminate\Contracts\Auth\Authenticatable;

// Página com as últimas coletas do check_mtr_route. Só lê os arquivos gravados por ele.
// (O LibreNMS trata todo .php desta pasta como gancho: não crie classes auxiliares aqui.)
class Page extends PageHook
{
    private const BASE = '/data/mtr-route';
    private const STAMP = '/^\d{4}-\d\d-\d\d_\d{6}$/';

    public function authorize(Authenticatable $user): bool
    {
        return $user->can('global-read');
    }

    public function data(): array
    {
        $targets = $this->targets();
        $host = request()->query('host');
        $selected = is_string($host) && isset($targets[$host]) ? $targets[$host] : null;

        $history = [];
        $shown = null;
        $stamp = request()->query('t');
        if ($selected) {
            $history = $this->history($selected['folder'], 48);
            if (is_string($stamp) && preg_match(self::STAMP, $stamp)) {
                $shown = $this->read($selected['folder'] . '/history/' . $stamp . '.json');
            }
            $shown ??= $selected['last'];
        }

        return [
            'title' => 'MTR Route',
            'targets' => $targets,
            'selected' => $selected,
            'history' => $history,
            'shown' => $shown,
        ];
    }

    /** Destinos cadastrados como serviço mtr_route, com a última coleta de cada um. */
    private function targets(): array
    {
        $targets = [];
        $services = Service::with('device')->where('service_type', 'mtr_route')->orderBy('service_name')->get();
        foreach ($services as $service) {
            $host = $service->service_ip ?: $service->device?->hostname;
            if (! $host || isset($targets[$host])) {
                continue;
            }
            // mesma regra de folder_name() do mtr_route.py
            $folder = ltrim(preg_replace('/[^A-Za-z0-9_.-]/', '_', $host), '.') ?: '_';
            $targets[$host] = [
                'host' => $host,
                'name' => $service->service_name ?: $host,
                'folder' => $folder,
                'last' => $this->read($folder . '/last.json'),
                'recent' => array_reverse($this->history($folder, 12)),
            ];
        }

        return $targets;
    }

    /** As coletas mais recentes primeiro. */
    private function history(string $folder, int $limit): array
    {
        $files = glob(self::BASE . '/' . $folder . '/history/*.json') ?: [];
        rsort($files);
        $items = [];
        foreach (array_slice($files, 0, $limit) as $file) {
            $data = $this->read($folder . '/history/' . basename($file));
            if ($data) {
                $items[basename($file, '.json')] = $data;
            }
        }

        return $items;
    }

    private function read(string $path): ?array
    {
        $text = @file_get_contents(self::BASE . '/' . $path);
        $data = $text === false ? null : json_decode($text, true);

        return is_array($data) ? $data : null;
    }
}
