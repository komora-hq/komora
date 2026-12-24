import type { VariantProps } from 'class-variance-authority'
import { cn } from 'cn'
import { Link, type LinkProps } from 'react-router'
import { buttonVariants } from './ui/button'

/** A link that looks like a button. */
export function ButtonLink({
  variant,
  size,
  className,
  ...props
}: LinkProps & { className?: string } & VariantProps<typeof buttonVariants>) {
  return <Link {...props} className={cn(buttonVariants({ variant, size }), className)} />
}
