"""Phần 0.5 — Công cụ xem khác biệt & áp dụng hồ sơ cấu hình Moon (`safe` | `recommended`).

Mặc định chỉ in bảng so sánh (dry-run), tuyệt đối không in API key / mật khẩu trong `.env`.
Dùng `--apply` để cập nhật dòng `MOON_PROFILE=<profile>` trong `.env`.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings, load_profile_definitions  # noqa: E402


def compute_profile_diff(target_profile: str, env_file: Path | None = None) -> Dict[str, Any]:
    defs = load_profile_definitions().get("profiles") or {}
    if target_profile not in defs:
        raise ValueError(f"Hồ sơ không hợp lệ: {target_profile}. Chọn một trong: {list(defs.keys())}")

    current = Settings(_env_file=str(env_file) if env_file and env_file.is_file() else None)
    target = Settings(
        _env_file=str(env_file) if env_file and env_file.is_file() else None,
        MOON_PROFILE=target_profile,  # type: ignore[arg-type]
    )

    spec = defs[target_profile]
    flags_spec = spec.get("flags") or {}
    all_flag_keys = sorted(
        set(flags_spec.keys())
        | {k for p in defs.values() for k in (p.get("flags") or {}).keys()}
    )

    changes: List[Dict[str, Any]] = []
    for key in all_flag_keys:
        cur_val = getattr(current, key, None)
        tgt_val = getattr(target, key, None)
        entry = flags_spec.get(key)
        reason = entry.get("reason", "") if isinstance(entry, dict) else ""
        if cur_val != tgt_val:
            changes.append(
                {
                    "flag": key,
                    "current": cur_val,
                    "target": tgt_val,
                    "reason": reason,
                }
            )
    return {
        "current_profile": current.MOON_PROFILE,
        "target_profile": target_profile,
        "description": spec.get("description", ""),
        "changed_count": len(changes),
        "changes": changes,
    }


def apply_profile_to_env(target_profile: str, env_file: Path) -> None:
    lines = env_file.read_text(encoding="utf-8").splitlines() if env_file.is_file() else []
    updated = False
    out_lines: List[str] = []
    for ln in lines:
        if ln.strip().startswith("MOON_PROFILE="):
            out_lines.append(f"MOON_PROFILE={target_profile}")
            updated = True
        else:
            out_lines.append(ln)
    if not updated:
        out_lines.append(f"MOON_PROFILE={target_profile}")
    env_file.write_text("\n".join(out_lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Xem khác biệt & áp dụng MOON_PROFILE (safe | recommended)")
    parser.add_argument("profile", choices=["safe", "recommended"], help="Tên hồ sơ cần xem/áp dụng")
    parser.add_argument("--env-file", default=str(ROOT_DIR / ".env"), help="Đường dẫn file .env")
    parser.add_argument("--apply", action="store_true", help="Ghi MOON_PROFILE vào .env (mặc định chỉ xem diff)")
    args = parser.parse_args()

    env_path = Path(args.env_file)
    diff = compute_profile_diff(args.profile, env_file=env_path)
    print(json.dumps(diff, ensure_ascii=False, indent=2))

    if args.apply:
        apply_profile_to_env(args.profile, env_path)
        print(f"Đã cập nhật MOON_PROFILE={args.profile} vào {env_path.name}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
