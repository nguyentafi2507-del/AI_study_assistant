import Image from "next/image";

interface MoonLogoProps {
  size?: number;
  className?: string;
  priority?: boolean;
}

/** Logo Moon (frontend/public/brand/moon-logo.png), bo góc để che viền mờ của ảnh gốc. */
export function MoonLogo({ size = 36, className = "", priority = false }: MoonLogoProps) {
  return (
    <span className={`moon-logo inline-block ${className}`} style={{ width: size, height: size }}>
      <Image
        src="/brand/moon-logo.png"
        alt="Moon"
        width={size * 2}
        height={size * 2}
        priority={priority}
        className="w-full h-full object-cover"
        style={{ transform: "scale(1.06)" }}
      />
    </span>
  );
}
