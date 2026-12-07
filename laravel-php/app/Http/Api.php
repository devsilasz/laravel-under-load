<?php

namespace App\Http;

use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use App\Workload;

final class Api
{
    public static function error(int $status): JsonResponse
    {
        [$code, $message] = match ($status) {
            400 => ['bad_request', 'Requisição inválida.'],
            404 => ['not_found', 'Recurso não encontrado.'],
            405 => ['method_not_allowed', 'Método não permitido.'],
            413 => ['payload_too_large', 'Corpo muito grande.'],
            415 => ['unsupported_media_type', 'Use application/json.'],
            422 => ['validation_error', 'Dados inválidos.'],
            default => ['internal_error', 'Erro interno.'],
        };
        return response()->json(['error' => ['code' => $code, 'message' => $message]], $status);
    }

    public function health(): JsonResponse
    {
        return response()->json(['status' => 'ok']);
    }

    private function parameters(Request $request, array $rules): ?array
    {
        $raw = $request->server('QUERY_STRING', '');
        $values = array_map(fn ($rule) => $rule[0], $rules);
        $seen = [];
        foreach ($raw === '' ? [] : explode('&', $raw) as $pair) {
            if ($pair === '') continue;
            [$key, $value] = array_pad(explode('=', $pair, 2), 2, '');
            $key = urldecode($key);
            $value = urldecode($value);
            if (!isset($rules[$key]) || isset($seen[$key]) ||
                !preg_match('/^[1-9][0-9]{0,8}$/D', $value) || (int) $value > $rules[$key][1]) {
                return null;
            }
            $seen[$key] = true;
            $values[$key] = (int) $value;
        }
        return $values;
    }

    public function index(Request $request): JsonResponse
    {
        $params = $this->parameters($request, ['page' => [1, 1000000], 'per_page' => [20, 100]]);
        if ($params === null) return self::error(422);
        ['page' => $page, 'per_page' => $perPage] = $params;
        $offset = ($page - 1) * $perPage;
        $total = (int) DB::selectOne('SELECT COUNT(*) AS total FROM posts')->total;
        $posts = DB::select('SELECT id, title, body FROM posts ORDER BY id ASC LIMIT ? OFFSET ?', [$perPage, $offset]);
        return response()->json(['data' => $posts, 'meta' => ['page' => $page, 'per_page' => $perPage, 'total' => $total]]);
    }

    public function show(string $id): JsonResponse
    {
        if (!preg_match('/^[1-9][0-9]{0,8}$/D', $id)) return self::error(404);
        $post = DB::selectOne('SELECT id, title, body FROM posts WHERE id = ?', [(int) $id]);
        return $post ? response()->json(['data' => $post]) : self::error(404);
    }

    public function store(Request $request): JsonResponse
    {
        $raw = $request->getContent();
        if (strlen($raw) > 65536) return self::error(413);
        $type = strtolower(trim(explode(';', $request->header('Content-Type', ''))[0]));
        if ($type !== 'application/json') return self::error(415);
        try {
            $input = json_decode($raw, false, 128, JSON_THROW_ON_ERROR);
        } catch (\JsonException) {
            return self::error(400);
        }
        if (!$input instanceof \stdClass || array_diff(array_keys((array) $input), ['title', 'body'])) {
            return self::error(422);
        }
        foreach (['title' => 200, 'body' => 10000] as $key => $max) {
            $value = $input->$key ?? null;
            if (!is_string($value) || strlen($value) < 1 || strlen($value) > $max || str_contains($value, "\0")) {
                return self::error(422);
            }
        }
        $post = DB::selectOne(
            'INSERT INTO posts (title, body) VALUES (?, ?) RETURNING id, title, body',
            [$input->title, $input->body],
        );
        return response()->json(['data' => $post], 201);
    }

    public function cpu(Request $request): JsonResponse
    {
        $params = $this->parameters($request, ['limit' => [50000, 100000]]);
        if ($params === null) return self::error(422);
        return response()->json(Workload::primes($params['limit']));
    }
}
