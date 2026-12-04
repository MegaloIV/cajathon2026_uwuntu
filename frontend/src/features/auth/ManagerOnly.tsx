import { Lock } from "lucide-react";
import { Card } from "@/components/ui/Card";
import { Reveal } from "@/components/ui/Reveal";

export function ManagerOnly() {
  return (
    <Reveal>
      <Card className="mx-auto mt-6 max-w-[520px] p-8 text-center">
        <span className="mx-auto grid h-14 w-14 place-items-center rounded-full bg-sunken text-muted">
          <Lock size={22} />
        </span>
        <h2 className="mt-4 font-display text-[22px] font-bold tracking-[-0.015em]">
          Solo para gerencia
        </h2>
        <p className="mt-1 text-[14px] text-muted">
          Esta vista la ven los supervisores y los gerentes. Con tu rol puedes evaluar clientes y
          reprogramar deudas.
        </p>
      </Card>
    </Reveal>
  );
}
