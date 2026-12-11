interface IrisLogoProps {
  className?: string;
}

export function IrisLogo({ className = "h-9 w-9" }: IrisLogoProps) {
  return (
    <img
      src="/iris-logo.png"
      alt="Iris"
      className={`${className} rounded-xl object-cover select-none`}
      draggable={false}
    />
  );
}
