<?php

namespace App\Plugins\MtrRoute;

use App\Plugins\Hooks\MenuEntryHook;
use Illuminate\Contracts\Auth\Authenticatable;

// entrada "MTR Route" no menu Plugins
class Menu extends MenuEntryHook
{
    public function authorize(Authenticatable $user, array $settings = []): bool
    {
        return $user->can('global-read');
    }
}
