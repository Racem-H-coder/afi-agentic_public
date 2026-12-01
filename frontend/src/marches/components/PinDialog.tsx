import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";

/** The typed value lives in this form only: it is unmounted (and forgotten) when the dialog closes. */
function PinForm({ onClose, onSubmit }: { onClose: () => void; onSubmit: (pin: string) => void }) {
  const { t } = useTranslation();
  const [value, setValue] = useState("");
  const [invalid, setInvalid] = useState(false);
  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        const pin = value.trim();
        // The PIN travels in an HTTP header: printable ASCII only (e.g. Latin digits).
        if (!/^[\x20-\x7e]+$/.test(pin)) return setInvalid(true);
        onSubmit(pin);
      }}
    >
      <Input type="password" dir="ltr" autoFocus autoComplete="off" aria-label={t("action.pin_label")} placeholder={t("action.pin_label")} value={value} onChange={(e) => (setValue(e.target.value), setInvalid(false))} />
      {invalid && <p className="text-xs text-status-red">{t("action.pin_invalid")}</p>}
      <div className="flex justify-end gap-2">
        <Button type="button" variant="ghost" onClick={onClose}>
          {t("common.close")}
        </Button>
        <Button type="submit" variant="brand" disabled={!value.trim()}>
          {t("action.pin_ok")}
        </Button>
      </div>
    </form>
  );
}

export function PinDialog({ open, onClose, onSubmit }: { open: boolean; onClose: () => void; onSubmit: (pin: string) => void }) {
  const { t } = useTranslation();
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-sm">
        <DialogHeader>
          <DialogTitle>{t("action.pin_title")}</DialogTitle>
          <DialogDescription>{t("action.pin_desc")}</DialogDescription>
        </DialogHeader>
        <PinForm onClose={onClose} onSubmit={onSubmit} />
      </DialogContent>
    </Dialog>
  );
}
