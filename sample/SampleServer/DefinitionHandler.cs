using System;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.Extensions.Logging;
using OmniSharp.Extensions.LanguageServer.Protocol;                  // TextDocumentSelector  // 4.1
using OmniSharp.Extensions.LanguageServer.Protocol.Document;        // IDefinitionHandler
using OmniSharp.Extensions.LanguageServer.Protocol.Models;          // LSP models
using LspCap = OmniSharp.Extensions.LanguageServer.Protocol.Client.Capabilities;    // 6.1 별칭: Client.Capabilities
using Range = OmniSharp.Extensions.LanguageServer.Protocol.Models.Range;            // LSP Range 별칭(모호성 제거) // 7.1

namespace SampleServer
{
    // 최소 동작용 Definition 핸들러
    // 추후 Roslyn 연동 및 실제 범위 계산(중괄호 포함 targetRange)로 확장 예정
    public class DefinitionHandler : IDefinitionHandler,
        OmniSharp.Extensions.LanguageServer.Protocol.IRegistration<OmniSharp.Extensions.LanguageServer.Protocol.Models.DefinitionRegistrationOptions, LspCap.DefinitionCapability>
    {
        private readonly ILogger<DefinitionHandler> _logger;

        public DefinitionHandler(ILogger<DefinitionHandler> logger)
        {
            _logger = logger;
        }

        // Registration 옵션(문서 선택자)
        OmniSharp.Extensions.LanguageServer.Protocol.Models.DefinitionRegistrationOptions OmniSharp.Extensions.LanguageServer.Protocol.IRegistration<OmniSharp.Extensions.LanguageServer.Protocol.Models.DefinitionRegistrationOptions, LspCap.DefinitionCapability>.GetRegistrationOptions(
            LspCap.DefinitionCapability capability,
            LspCap.ClientCapabilities clientCapabilities
        )
        {
            return new DefinitionRegistrationOptions
            {
                DocumentSelector = TextDocumentSelector.ForLanguage("csharp")    // 31 (DocumentSelector → TextDocumentSelector)
            };
        }

        // 현재는 라우팅/동작 확인을 위한 폴백 구현만 제공
        public async Task<LocationOrLocationLinks?> Handle(DefinitionParams request, CancellationToken cancellationToken)
        {
            try
            {
                await Task.Yield();

                var uri = request.TextDocument.Uri;

                // 폴백: 동일 파일의 (0,0)-(0,0)
                var loc = new Location
                {
                    Uri = uri,
                    Range = new Range(new Position(0, 0), new Position(0, 0))
                };
                // 배열 반환 → LocationOrLocationLinks로 변환(명시 캐스팅)
                return new LocationOrLocationLink[] { (LocationOrLocationLink)loc };
            }
            catch (Exception ex)
            {
                _logger.LogWarning(ex, "Definition resolution failed, falling back.");
                var loc = new Location
                {
                    Uri = request.TextDocument.Uri,
                    Range = new Range(new Position(0, 0), new Position(0, 0))
                };
                return new LocationOrLocationLink[] { (LocationOrLocationLink)loc };
            }
        }
    }
}