import type { ComponentProps } from "react";
import { buttonClasses, type ButtonVariant } from "./buttonClasses";

interface ButtonProps extends ComponentProps<"button"> {
  variant?: ButtonVariant;
}

export function Button({ variant = "primary", className = "", ...props }: ButtonProps) {
  return <button className={buttonClasses(variant, className)} {...props} />;
}
