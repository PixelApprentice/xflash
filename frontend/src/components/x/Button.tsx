import { Button, type ButtonProps } from "@/components/ui/button";

/** Shared product controls retain the original Xflash visual variants. */
export function XButton({ className = "", ...props }: ButtonProps) {
  return <Button variant="plain" size="plain" className={`x-control ${className}`} {...props} />;
}