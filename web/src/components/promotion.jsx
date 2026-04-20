import { FEATURES } from '../config/features';

export function CommunityButton({ onClick }) {
  return (
    <button
      onClick={onClick}
      className="rounded-lg border border-[var(--light-gray)] px-2 py-1.5 text-sm hover:border-black hover:bg-black hover:text-white md:px-3"
      type="button"
    >
      Community
    </button>
  );
}

export function CommunityModal({ open, onClose }) {
  if (!open) return null;

  const promotion = FEATURES.promotion || {};

  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/40 p-4">
      <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl">
        <div className="mb-2 text-lg font-semibold">
          {promotion.modalTitle || promotion.groupName || 'Community'}
        </div>
        {promotion.groupSubtitle ? (
          <p className="mb-4 text-sm text-[var(--gray)]">{promotion.groupSubtitle}</p>
        ) : null}
        {promotion.qrCodePath ? (
          <img
            src={promotion.qrCodePath}
            alt={promotion.groupName || 'community qr'}
            className="mx-auto mb-4 h-48 w-48 rounded-xl border border-[var(--light-gray)] object-contain"
          />
        ) : null}
        {promotion.footerText ? (
          <p className="mb-4 text-sm text-[var(--gray)]">{promotion.footerText}</p>
        ) : null}
        <div className="flex justify-end">
          <button
            onClick={onClose}
            className="rounded-lg bg-black px-4 py-2 text-sm text-white hover:opacity-90"
            type="button"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
